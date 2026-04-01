from __future__ import annotations

import copy
import logging
import time

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.api.schemas.chat import (
    ChatMessageRequest,
    ChatSessionRequest,
    ContactInput,
    IncomingMessagePayload,
)
from app.api.schemas.webhook import GHLWebhookPayload
from app.models.enums import MessageAuthor, MessageContentType
from app.repositories.contact_repository import ContactRepository
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.evolution_list_repository import EvolutionListRepository
from app.repositories.message_repository import MessageRepository
from app.services.chat_service import ChatService
from app.services.ghl_client import GHLClient

logger = logging.getLogger(__name__)

RESET_KEYWORDS = {"#reset", "/reset", "reset_test"}


def _ghl_message_to_author(msg: dict) -> MessageAuthor:
    """Mapeia direção/tipo GHL para autor interno."""
    direction = (msg.get("direction") or "").lower()
    if direction == "inbound":
        return MessageAuthor.CLIENT
    if direction == "outbound":
        return MessageAuthor.AI
    # fallback por campo 'type' numérico (20 = inbound WhatsApp)
    msg_type = msg.get("type", 0)
    return MessageAuthor.CLIENT if msg_type in (1, 20) else MessageAuthor.AI


def _message_content(msg: dict) -> str:
    return (
        msg.get("body")
        or msg.get("message")
        or msg.get("text")
        or ""
    ).strip()


class WebhookHandlerService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.chat = ChatService(db)
        self.ghl = GHLClient()
        self.contacts_repo = ContactRepository(db)
        self.conversations_repo = ConversationRepository(db)
        self.evolution_lists = EvolutionListRepository(db)
        self.messages_repo = MessageRepository(db)

    # ------------------------------------------------------------------
    # Reset
    # ------------------------------------------------------------------

    def _hard_reset_by_phone(self, phone: str) -> bool:
        """
        Remove todos os registros do contato do banco, na ordem correta dos FKs.
        Retorna True se encontrou e deletou, False se o contato não existia.
        """
        contact = self.contacts_repo.find_by_phone(phone)
        if not contact:
            return False

        conv_ids_result = self.db.execute(
            sa.text("SELECT id FROM conversations WHERE contact_id = :cid"),
            {"cid": contact.id},
        ).fetchall()
        conv_ids = [row[0] for row in conv_ids_result]

        if conv_ids:
            placeholders = ",".join(f"'{c}'" for c in conv_ids)
            for table in (
                "agent_runs",
                "maestro_outputs",
                "processing_cycles",
                "conversation_context",
                "evolution_list",
                "messages",
            ):
                self.db.execute(
                    sa.text(f"DELETE FROM {table} WHERE conversation_id IN ({placeholders})")
                )
            self.db.execute(
                sa.text(f"DELETE FROM conversations WHERE id IN ({placeholders})")
            )

        self.db.execute(
            sa.text("DELETE FROM contacts WHERE id = :cid"),
            {"cid": contact.id},
        )
        self.db.commit()
        return True

    # ------------------------------------------------------------------
    # Resolve / create internal conversation
    # ------------------------------------------------------------------

    def _resolve_conversation_id(
        self,
        phone: str,
        full_name: str | None,
        initial_vehicle_interest: str | None = None,
    ) -> str:
        contact = self.contacts_repo.find_by_phone(phone)
        if contact:
            conv = self.conversations_repo.find_latest_by_contact_id(contact.id)
            if conv:
                return conv.id

        result = self.chat.create_or_resume_session(
            ChatSessionRequest(
                conversation_id=None,
                contact=ContactInput(name=full_name, phone=phone),
                channel="whatsapp",
                initial_vehicle_interest=initial_vehicle_interest,
            )
        )
        return result.conversation.id

    def _bind_external_contact(self, *, conversation_id: str, ghl_contact_id: str, ghl_location_id: str | None = None) -> None:
        evolution_list = self.evolution_lists.get(conversation_id)
        if evolution_list is None:
            return
        # Deep copy para garantir que SQLAlchemy detecte a mudança no campo JSON
        data = copy.deepcopy(evolution_list.data_json)
        amc = data.setdefault("amc", {})
        changed = False
        if amc.get("external_contact_id") != ghl_contact_id:
            amc["external_contact_id"] = ghl_contact_id
            changed = True
            print(f"[WEBHOOK] Binding external_contact_id={ghl_contact_id} → conversation={conversation_id}", flush=True)
        if ghl_location_id and amc.get("external_location_id") != ghl_location_id:
            amc["external_location_id"] = ghl_location_id
            changed = True
        if not changed:
            return
        evolution_list.version += 1
        evolution_list.data_json = data  # novo objeto → SQLAlchemy detecta mudança
        self.evolution_lists.save(evolution_list)

    # ------------------------------------------------------------------
    # Seed histórico GHL → banco interno
    # ------------------------------------------------------------------

    def _sync_ghl_messages(self, conversation_id: str, ghl_messages: list[dict]) -> list[str]:
        """
        Sincroniza mensagens GHL com o banco interno de forma incremental.

        Na primeira vez: insere todas as mensagens (seed completo).
        Nas vezes seguintes: insere apenas mensagens novas que ainda não existem no banco,
        comparando pelo conteúdo das últimas N mensagens do cliente.

        Retorna a lista de conteúdos das mensagens CLIENT inseridas nesta rodada
        (novas mensagens do lead recebidas durante o bounce window).
        """
        existing = self.messages_repo.list_by_conversation(conversation_id)

        if not existing:
            # Seed completo — primeira vez
            seeded = 0
            for msg in ghl_messages:
                content = _message_content(msg)
                if not content:
                    continue
                author = _ghl_message_to_author(msg)
                self.messages_repo.create(
                    conversation_id=conversation_id,
                    author=author,
                    content=content,
                    content_type=MessageContentType.TEXT,
                )
                seeded += 1
            self.db.flush()
            print(f"[WEBHOOK] Seed completo: {seeded} mensagens inseridas.", flush=True)
            return []

        # Sync incremental — determina quais mensagens GHL ainda não estão no banco.
        # Usa os últimos N conteúdos do banco como âncora para não duplicar.
        existing_contents: set[str] = {m.content for m in existing}

        new_messages: list[dict] = []
        for msg in ghl_messages:
            content = _message_content(msg)
            if not content or content in existing_contents:
                continue
            new_messages.append(msg)

        if not new_messages:
            print("[WEBHOOK] Sync: nenhuma mensagem nova encontrada.", flush=True)
            return []

        new_client_contents: list[str] = []
        for msg in new_messages:
            content = _message_content(msg)
            author = _ghl_message_to_author(msg)
            self.messages_repo.create(
                conversation_id=conversation_id,
                author=author,
                content=content,
                content_type=MessageContentType.TEXT,
            )
            if author == MessageAuthor.CLIENT:
                new_client_contents.append(content)

        self.db.flush()
        print(f"[WEBHOOK] Sync incremental: {len(new_messages)} nova(s) mensagem(ns) inserida(s).", flush=True)
        return new_client_contents

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------

    def handle_inbound_message(self, payload: GHLWebhookPayload) -> None:
        contact_id = payload.contact_id
        phone = payload.phone
        message_body = payload.message_body()

        if not contact_id or not phone or not message_body:
            logger.warning("Webhook ignorado: campos obrigatórios ausentes.")
            return

        print(f"[WEBHOOK] {payload.full_name} ({phone}) → \"{message_body}\"", flush=True)

        # Comando de reset: apaga todos os dados do contato no banco
        if message_body.strip().lower() in RESET_KEYWORDS:
            deleted = self._hard_reset_by_phone(phone)
            status_msg = "✅ Teste reiniciado. Próxima mensagem começa do zero." if deleted else "⚠️ Nenhum dado encontrado para resetar."
            print(f"[WEBHOOK] Reset solicitado → {status_msg}", flush=True)
            try:
                ghl_conversation_id = self.ghl.search_conversation(contact_id)
                if ghl_conversation_id:
                    self.ghl.send_message(
                        conversation_id=ghl_conversation_id,
                        contact_id=contact_id,
                        message=status_msg,
                    )
            except Exception as exc:
                logger.warning("Reset: falha ao enviar confirmação via GHL (%s) — reset no banco foi concluído.", exc)
            return

        # 1. Resolve conversation interna (cria ou retoma por telefone)
        vehicle_interest = (payload.model_extra or {}).get("Veículo de Interesse") or None
        conversation_id = self._resolve_conversation_id(phone, payload.full_name, vehicle_interest)
        self._bind_external_contact(
            conversation_id=conversation_id,
            ghl_contact_id=contact_id,
            ghl_location_id=payload.location.id if payload.location else None,
        )
        print(f"[WEBHOOK] conversation_id interno: {conversation_id}", flush=True)

        # 2. Busca TODOS os conversations GHL do contato
        ghl_conversations = self.ghl.list_conversations(contact_id)
        print(f"[WEBHOOK] {len(ghl_conversations)} conversa(s) GHL encontrada(s).", flush=True)

        if not ghl_conversations:
            print("[WEBHOOK] Nenhuma conversa GHL. Abortando.", flush=True)
            return

        # 3. Coleta mensagens de TODOS os conversations, ordenadas oldest → newest
        all_ghl_messages = self.ghl.get_all_messages_for_contact(contact_id)
        print(f"[WEBHOOK] Total de mensagens GHL: {len(all_ghl_messages)}", flush=True)

        # 4. Sync incremental: seed na primeira vez ou insere mensagens novas
        new_client_messages = self._sync_ghl_messages(conversation_id, all_ghl_messages)

        # 5. Consolida todas as mensagens novas do lead (bounce window) numa única entrada
        # para o pipeline de IA processar como um turno coeso.
        if new_client_messages:
            # Múltiplas mensagens novas do lead — consolida em uma só, separadas por \n
            consolidated = "\n".join(new_client_messages)
            print(f"[WEBHOOK] Consolidando {len(new_client_messages)} msg(s) do lead: {consolidated!r}", flush=True)
        else:
            # Primeira mensagem (seed) ou fallback para o payload original
            consolidated = message_body

        # 5. Processa a mensagem atual pelo pipeline de IA
        msg_req = ChatMessageRequest(
            conversation_id=conversation_id,
            message=IncomingMessagePayload(content=consolidated),
        )
        result = self.chat.send_message(msg_req)

        # 6. Envia resposta via GHL (conversation mais recente = primeiro da lista)
        ghl_conversation_id = ghl_conversations[0].get("id")
        ai_messages = [m for m in result.appended_messages if m.author == "AI"]

        if not ai_messages:
            print("[WEBHOOK] Nenhuma resposta AI gerada.", flush=True)
            return

        print(f"[WEBHOOK] Enviando {len(ai_messages)} mensagem(ns) → {ghl_conversation_id}", flush=True)

        for i, msg in enumerate(ai_messages):
            self.ghl.send_message(
                conversation_id=ghl_conversation_id,
                contact_id=contact_id,
                message=msg.content,
            )
            print(f"[WEBHOOK] Parte {i + 1}/{len(ai_messages)} enviada ({len(msg.content)} chars)", flush=True)
            if i < len(ai_messages) - 1:
                time.sleep(1.2)  # intervalo natural entre mensagens

        print("[WEBHOOK] Todas as partes enviadas.", flush=True)
