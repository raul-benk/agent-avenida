from __future__ import annotations

import copy
import logging
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas.chat import (
    AgentCostPayload,
    AgentLogPayload,
    ChatMessageRequest,
    ChatMessagesResponse,
    ChatSessionRequest,
    ChatSessionResponse,
    ChatStateResponse,
    ConversationPayload,
    DiagnosticsPayload,
    MaestroPayload,
    MessagePayload,
    ProcessingPayload,
    SchedulingPayload,
    SendMessageResponse,
    SidebarLeadPayload,
    SidebarPayload,
    SidebarPhasePayload,
    SidebarStatsPayload,
)
from app.models.conversation import Conversation
from app.models.conversation_context import ConversationContext
from app.models.enums import (
    ConversationChannel,
    ConversationEndReason,
    ConversationState,
    MessageAuthor,
    MessageContentType,
)
from app.models.evolution_list import EvolutionList
from app.models.processing_cycle import ProcessingCycle
from app.repositories.contact_repository import ContactRepository
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.conversation_context_repository import ConversationContextRepository
from app.repositories.evolution_list_repository import EvolutionListRepository
from app.repositories.message_repository import MessageRepository
from app.repositories.processing_cycle_repository import ProcessingCycleRepository
from app.services.communicator_service import CommunicatorService
from app.services.context_update_service import ContextUpdateService
from app.services.data_collector_service import DataCollectorService
from app.services.ghl_client import GHLClient, GHLRequestError
from app.repositories.agent_run_repository import AgentRunRepository
from app.repositories.maestro_output_repository import MaestroOutputRepository
from app.services.maestro_service import MaestroService
from app.services.openai_runner import LLMExecutionError
from app.services.processing_cycle_service import ProcessingCycleService
from app.core.config import get_settings
from app.services.scheduling_service import SchedulingService


logger = logging.getLogger(__name__)


class ChatService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.contacts = ContactRepository(db)
        self.conversations = ConversationRepository(db)
        self.contexts = ConversationContextRepository(db)
        self.evolution_lists = EvolutionListRepository(db)
        self.messages = MessageRepository(db)
        self.data_collector = DataCollectorService()
        self.processing_cycles = ProcessingCycleRepository(db)
        self.maestro_outputs = MaestroOutputRepository(db)
        self.agent_runs = AgentRunRepository(db)
        self.cycle_service = ProcessingCycleService(processing_cycles=self.processing_cycles)
        self.maestro = MaestroService(maestro_outputs=self.maestro_outputs, agent_runs=self.agent_runs)
        self.communicator = CommunicatorService(agent_runs=self.agent_runs)
        self.scheduling = SchedulingService()
        self.ghl = GHLClient()

    def create_or_resume_session(self, payload: ChatSessionRequest) -> ChatSessionResponse:
        if payload.conversation_id:
            conversation = self._get_or_404(payload.conversation_id)
            self.contacts.update_partial(
                conversation.contact,
                name=payload.contact.name,
                phone=payload.contact.phone,
                email=payload.contact.email,
            )
        else:
            channel = self._parse_channel(payload.channel)
            contact = self.contacts.create(
                name=payload.contact.name,
                phone=payload.contact.phone,
                email=payload.contact.email,
            )
            conversation = self.conversations.create(contact_id=contact.id, channel=channel)
            self._ensure_supporting_records(conversation.id)
            if payload.initial_vehicle_interest and payload.initial_vehicle_interest.strip():
                self._seed_initial_interest(conversation.id, payload.initial_vehicle_interest.strip())

        messages = self.messages.list_by_conversation(conversation.id)
        evolution_list = self.evolution_lists.get(conversation.id)
        latest_maestro = self.maestro.get_latest_payload(conversation.id)
        latest_cycle = self.processing_cycles.get_latest(conversation.id)
        self.db.commit()
        self.db.refresh(conversation)

        return ChatSessionResponse(
            conversation=self._serialize_conversation(conversation),
            messages=[self._serialize_message(message) for message in messages],
            sidebar=self._build_sidebar(
                conversation,
                len(messages),
                evolution_list.data_json if evolution_list else None,
            ),
            maestro=self._serialize_maestro(latest_maestro),
            processing=self._serialize_processing(latest_cycle),
            scheduling=self._serialize_scheduling(evolution_list.data_json if evolution_list else None),
            diagnostics=self._serialize_diagnostics(conversation.id),
        )

    def send_message(self, payload: ChatMessageRequest) -> SendMessageResponse:
        conversation = self._get_or_404(payload.conversation_id)

        if conversation.state == ConversationState.ENCERRADA:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="conversation_closed",
            )
        if not payload.message.content.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="empty_message_content",
            )

        author = self._parse_message_author(payload.message.author)
        content_type = self._parse_content_type(payload.message.content_type)

        message = self.messages.create(
            conversation_id=conversation.id,
            author=author,
            content=payload.message.content.strip(),
            content_type=content_type,
        )
        cycle = self.cycle_service.start(conversation_id=conversation.id)

        try:
            self._update_context_snapshot(conversation.id, message.author.value, message.content, message.created_at)
            cycle = self.cycle_service.mark_context_updated(cycle)
            conversation.last_message_at = message.created_at
            self.db.flush()

            all_messages = self.messages.list_by_conversation(conversation.id)
            evolution_list = self._update_evolution_list(conversation.id, all_messages)
            self._sync_contact_from_evolution(conversation, evolution_list.data_json)
            evolution_list = self._apply_scheduling_pre_maestro(
                conversation=conversation,
                evolution_list=evolution_list,
                latest_client_message=message.content,
            )
            cycle = self.cycle_service.mark_list_info_updated(cycle)
            maestro_decision = self._run_maestro(conversation, evolution_list.data_json, all_messages, cycle.id)
            cycle = self.cycle_service.mark_maestro_ran(cycle)
            evolution_list = self._apply_scheduling_post_maestro(evolution_list=evolution_list, maestro_payload=maestro_decision)
            self._apply_conversation_outcome(
                conversation=conversation,
                maestro_payload=maestro_decision,
                evolution_data=evolution_list.data_json,
            )
            ai_messages, communicator_reply = self._run_communicator(
                conversation,
                evolution_list.data_json,
                maestro_decision,
                all_messages,
            )
            evolution_list = self._apply_communicator_flags(
                evolution_list=evolution_list,
                asked_name=communicator_reply.asked_name if communicator_reply is not None else False,
                offered_visit=communicator_reply.offered_visit if communicator_reply is not None else False,
                maestro_payload=maestro_decision,
            )
            evolution_list = self._run_ghl_command_actions(
                conversation=conversation,
                evolution_list=evolution_list,
                maestro_payload=maestro_decision,
            )
            if ai_messages:
                all_messages.extend(ai_messages)
            cycle = self.cycle_service.complete(cycle)
        except LLMExecutionError as exc:
            self.cycle_service.fail(cycle)
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=exc.detail,
            ) from exc
        except Exception:
            self.cycle_service.fail(cycle)
            raise

        self.db.commit()
        self.db.refresh(conversation)

        return SendMessageResponse(
            conversation=self._serialize_conversation(conversation),
            appended_messages=[
                self._serialize_message(message),
                *[self._serialize_message(ai_message) for ai_message in ai_messages],
            ],
            sidebar=self._build_sidebar(
                conversation,
                len(all_messages),
                evolution_list.data_json,
            ),
            maestro=self._serialize_maestro(maestro_decision),
            processing=self._serialize_processing(cycle),
            scheduling=self._serialize_scheduling(evolution_list.data_json),
            diagnostics=self._serialize_diagnostics(conversation.id),
        )

    def list_messages(self, conversation_id: str) -> ChatMessagesResponse:
        conversation = self._get_or_404(conversation_id)
        messages = self.messages.list_by_conversation(conversation.id)

        return ChatMessagesResponse(
            conversation_id=conversation.id,
            messages=[self._serialize_message(message) for message in messages],
        )

    def get_state(self, conversation_id: str) -> ChatStateResponse:
        conversation = self._get_or_404(conversation_id)
        messages = self.messages.list_by_conversation(conversation.id)
        evolution_list = self.evolution_lists.get(conversation.id)
        latest_maestro = self.maestro.get_latest_payload(conversation.id)
        latest_cycle = self.processing_cycles.get_latest(conversation.id)

        return ChatStateResponse(
            conversation=self._serialize_conversation(conversation),
            sidebar=self._build_sidebar(
                conversation,
                len(messages),
                evolution_list.data_json if evolution_list else None,
            ),
            maestro=self._serialize_maestro(latest_maestro),
            processing=self._serialize_processing(latest_cycle),
            scheduling=self._serialize_scheduling(evolution_list.data_json if evolution_list else None),
            diagnostics=self._serialize_diagnostics(conversation.id),
        )

    def _ensure_supporting_records(self, conversation_id: str) -> None:
        initial_data, active_chunks = self.data_collector.build_initial_state()
        context = ConversationContext(
            conversation_id=conversation_id,
            fifo_messages_json={"messages": [], "window_size": 13},
            message_count=0,
        )
        evolution_list = EvolutionList(
            conversation_id=conversation_id,
            version=1,
            data_json=initial_data,
            active_chunks_json=active_chunks,
        )
        self.db.add(context)
        self.db.add(evolution_list)
        self.db.flush()

    def _update_context_snapshot(self, conversation_id: str, author: str, content: str, created_at: datetime) -> None:
        context = self.contexts.get(conversation_id)
        if context is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="conversation_context_not_found",
            )

        snapshot, message_count = ContextUpdateService.append_message(
            current_snapshot=context.fifo_messages_json,
            author=author,
            content=content,
            created_at=created_at,
            current_message_count=context.message_count,
        )
        context.fifo_messages_json = snapshot
        context.message_count = message_count
        self.contexts.save(context)

    def _update_evolution_list(self, conversation_id: str, messages: list[object]) -> EvolutionList:
        evolution_list = self.evolution_lists.get(conversation_id)
        if evolution_list is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="evolution_list_not_found",
            )

        updated_data, active_chunks = self.data_collector.update_from_messages(
            current_data=evolution_list.data_json,
            current_active_chunks=evolution_list.active_chunks_json,
            messages=messages,
        )
        evolution_list.version += 1
        evolution_list.data_json = updated_data
        evolution_list.active_chunks_json = active_chunks
        return self.evolution_lists.save(evolution_list)

    def _seed_initial_interest(self, conversation_id: str, initial_vehicle_interest: str) -> None:
        evolution_list = self.evolution_lists.get(conversation_id)
        if evolution_list is None:
            return

        updated_data, active_chunks = self.data_collector.update_from_messages(
            current_data=evolution_list.data_json,
            current_active_chunks=evolution_list.active_chunks_json,
            messages=[{"author": "CLIENT", "content": initial_vehicle_interest}],
        )
        updated_data.setdefault("metadata", {})
        updated_data["metadata"]["seeded_vehicle_interest"] = initial_vehicle_interest
        evolution_list.version += 1
        evolution_list.data_json = updated_data
        evolution_list.active_chunks_json = active_chunks
        self.evolution_lists.save(evolution_list)

    def _sync_contact_from_evolution(self, conversation: Conversation, evolution_data: dict) -> None:
        profile = evolution_data.get("lead", {}).get("profile", {})
        if not conversation.contact.name and profile.get("name"):
            conversation.contact.name = str(profile["name"])

    def _run_maestro(
        self,
        conversation: Conversation,
        evolution_data: dict,
        messages: list[object],
        cycle_id: str | None = None,
    ) -> dict:
        recent_messages = [
            {
                "author": getattr(message.author, "value", message.author),
                "content": message.content,
                "created_at": message.created_at.isoformat(),
            }
            for message in messages
        ]
        decision = self.maestro.decide(
            conversation=conversation,
            evolution_data=evolution_data,
            recent_messages=recent_messages,
            full_messages=[
                {
                    "author": getattr(message.author, "value", message.author),
                    "content": message.content,
                    "created_at": message.created_at.isoformat(),
                }
                for message in messages
            ],
            cycle_id=cycle_id,
        )
        return {
            "command": decision.command,
            "reason": decision.reason,
            "next_state": decision.next_state,
            "missing_fields": decision.missing_fields,
            "response_brief": decision.response_brief,
            "confidence": decision.confidence,
        }

    def _apply_scheduling_pre_maestro(
        self,
        *,
        conversation: Conversation,
        evolution_list: EvolutionList,
        latest_client_message: str,
    ) -> EvolutionList:
        updated_data, changed = self.scheduling.update_pre_maestro(
            current_data=evolution_list.data_json,
            conversation_state=conversation.state,
            latest_client_message=latest_client_message,
        )
        if not changed:
            return evolution_list
        evolution_list.version += 1
        evolution_list.data_json = updated_data
        return self.evolution_lists.save(evolution_list)

    def _run_ghl_command_actions(
        self,
        *,
        conversation: Conversation,
        evolution_list: EvolutionList,
        maestro_payload: dict,
    ) -> EvolutionList:
        # Deep copy garante que SQLAlchemy detecta a mudança ao reatribuir data_json
        data = copy.deepcopy(evolution_list.data_json)
        amc = data.setdefault("amc", {})
        actions = amc.setdefault("ghl_actions", {})
        scheduling = data.setdefault("scheduling", {})
        if not isinstance(scheduling, dict):
            scheduling = {}
            data["scheduling"] = scheduling
        command = str(maestro_payload.get("command") or "")
        contact_id = str(amc.get("external_contact_id") or "").strip()

        if not contact_id:
            logger.warning(
                "GHL actions skipped for conversation %s: external_contact_id not set (command=%s)",
                conversation.id,
                command,
            )
            return evolution_list

        changed = False

        if command == "CMD_ESCALAR_VENDEDOR":
            if not actions.get("escalation_note_created"):
                handoff_reason = str(amc.get("handoff_reason") or "ESCALADO")
                note_text = self._build_close_summary_note(
                    conversation=conversation,
                    evolution_data=data,
                    reason=handoff_reason,
                )
                try:
                    note_response = self.ghl.create_contact_note(contact_id=contact_id, body=note_text)
                    actions["escalation_note_created"] = True
                    actions["escalation_note_id"] = note_response.get("id") or note_response.get("noteId")
                    changed = True
                except GHLRequestError:
                    logger.exception("Failed to create escalation note for contact %s", contact_id)

            changed = self._ensure_workflow_action(
                actions=actions,
                flag_key="escalation_workflow_added",
                contact_id=contact_id,
                workflow_id=self.settings.ghl_workflow_escalation_id,
            ) or changed

        if command == "CMD_ENCERRAR_CONVERSA":
            if not actions.get("close_note_created"):
                note_text = self._build_close_summary_note(
                    conversation=conversation,
                    evolution_data=data,
                    reason="ENCERRAMENTO_SOLICITADO_CLIENTE",
                )
                try:
                    note_response = self.ghl.create_contact_note(contact_id=contact_id, body=note_text)
                    actions["close_note_created"] = True
                    actions["close_note_id"] = note_response.get("id") or note_response.get("noteId")
                    changed = True
                except GHLRequestError:
                    logger.exception("Failed to create close note for contact %s", contact_id)

            changed = self._ensure_workflow_action(
                actions=actions,
                flag_key="close_workflow_added",
                contact_id=contact_id,
                workflow_id=self.settings.ghl_workflow_close_id,
            ) or changed

        visit_interest = str(amc.get("visit_interest") or "")
        visit_mode = str(amc.get("visit_mode") or "")
        slot = scheduling.get("preferred_slot")

        print(
            f"[GHL_ACTIONS] conversation={conversation.id} command={command} "
            f"contact_id={contact_id!r} visit_interest={visit_interest!r} "
            f"visit_mode={visit_mode!r} slot={slot!r} "
            f"appointment_created={actions.get('appointment_created')} "
            f"scheduling_status={scheduling.get('status')}",
            flush=True,
        )

        # Quando Maestro decide CMD_INICIAR_AGENDAMENTO, o lead claramente quer agendar.
        # Se visit_interest não foi capturado pelo DataCollector (tokens não cobriram a expressão),
        # inferimos ACCEPTED a partir do comando e persistimos para que o appointment seja criado.
        if command == "CMD_INICIAR_AGENDAMENTO" and not visit_interest:
            visit_interest = "ACCEPTED"
            amc["visit_interest"] = "ACCEPTED"
            changed = True
            print(f"[GHL_ACTIONS] visit_interest inferred from CMD_INICIAR_AGENDAMENTO → ACCEPTED", flush=True)

        # Se visit_interest está ACCEPTED mas visit_mode não foi capturado (ex: "ir até aí" que
        # ativa visit_interest mas não visit_mode), default para VISIT para que o calendar_id seja resolvido.
        if visit_interest == "ACCEPTED" and not visit_mode:
            visit_mode = "VISIT"
            amc["visit_mode"] = "VISIT"
            changed = True
            print(f"[GHL_ACTIONS] visit_mode defaulted to VISIT (was empty)", flush=True)

        if command == "CMD_INICIAR_AGENDAMENTO" and visit_interest == "ACCEPTED" and not slot:
            calendar_id = self._resolve_calendar_id(visit_mode)
            slots_flag = f"slots_loaded_{visit_mode.lower() or 'unknown'}"
            print(
                f"[GHL_ACTIONS] loading slots calendar_id={calendar_id} flag={slots_flag} already_set={actions.get(slots_flag)}",
                flush=True,
            )
            if calendar_id and not actions.get(slots_flag):
                now = datetime.now()
                start_date = now.date().isoformat()
                end_date = (now + timedelta(days=14)).date().isoformat()
                free_slots = self.ghl.get_calendar_free_slots(
                    calendar_id=calendar_id,
                    start_date=start_date,
                    end_date=end_date,
                    timezone=self.settings.ghl_timezone,
                )
                print(f"[GHL_ACTIONS] free_slots returned {len(free_slots)} slots", flush=True)
                scheduling["available_slots"] = free_slots[:8]
                if free_slots and scheduling.get("status") in {"NOT_STARTED", "VISIT_ACCEPTED_PENDING_SELLER"}:
                    scheduling["status"] = "SLOTS_AVAILABLE"
                actions[slots_flag] = True
                changed = True

        if slot and visit_interest == "ACCEPTED" and not actions.get("appointment_created"):
            calendar_id = self._resolve_calendar_id(visit_mode)
            start_time_iso = self.ghl.parse_slot_to_iso(str(slot), timezone_name=self.settings.ghl_timezone)
            print(
                f"[GHL_ACTIONS] create_appointment slot={slot!r} iso={start_time_iso!r} "
                f"calendar_id={calendar_id!r} contact_id={contact_id!r}",
                flush=True,
            )
            if not calendar_id:
                print(f"[GHL_ACTIONS] SKIP appointment: calendar_id is empty (visit_mode={visit_mode!r})", flush=True)
            elif not start_time_iso:
                print(f"[GHL_ACTIONS] SKIP appointment: parse_slot_to_iso returned None for slot={slot!r}", flush=True)
            else:
                try:
                    response = self.ghl.create_appointment(
                        location_id=self.settings.ghl_location_id,
                        calendar_id=calendar_id,
                        contact_id=contact_id,
                        start_time_iso=start_time_iso,
                        timezone=self.settings.ghl_timezone,
                        title=f"Atendimento Avenida - {visit_mode or 'VISIT'}",
                    )
                    actions["appointment_created"] = True
                    actions["appointment_id"] = response.get("id") or response.get("appointmentId")
                    actions["appointment_start"] = start_time_iso
                    actions["appointment_calendar_id"] = calendar_id
                    scheduling["status"] = "CONFIRMED_API"
                    changed = True
                    print(f"[GHL_ACTIONS] appointment created id={actions['appointment_id']}", flush=True)
                except GHLRequestError as exc:
                    print(f"[GHL_ACTIONS] appointment FAILED status={exc.status_code} body={exc.body}", flush=True)
                    logger.exception("Failed to create appointment for contact %s", contact_id)
        elif slot and visit_interest == "ACCEPTED" and actions.get("appointment_created"):
            print(f"[GHL_ACTIONS] appointment already created, skipping", flush=True)
        elif slot and visit_interest != "ACCEPTED":
            print(f"[GHL_ACTIONS] SKIP appointment: visit_interest={visit_interest!r} is not ACCEPTED", flush=True)
        elif not slot:
            print(f"[GHL_ACTIONS] SKIP appointment: slot is empty", flush=True)

        if not changed:
            return evolution_list
        evolution_list.version += 1
        evolution_list.data_json = data
        return self.evolution_lists.save(evolution_list)

    def _resolve_calendar_id(self, visit_mode: str) -> str:
        if visit_mode == "VIDEO_CALL":
            return self.settings.ghl_calendar_video_id
        if visit_mode == "VISIT":
            return self.settings.ghl_calendar_visit_id
        return ""

    def _ensure_workflow_action(
        self,
        *,
        actions: dict,
        flag_key: str,
        contact_id: str,
        workflow_id: str,
    ) -> bool:
        if actions.get(flag_key):
            return False
        if not workflow_id:
            return False
        try:
            result = self.ghl.add_contact_to_workflow(contact_id=contact_id, workflow_id=workflow_id)
            if result.get("ok"):
                actions[flag_key] = True
                return True
        except GHLRequestError:
            logger.exception("Failed to add contact %s to workflow %s", contact_id, workflow_id)
        return False

    def _build_close_summary_note(
        self,
        *,
        conversation: Conversation,
        evolution_data: dict,
        reason: str,
    ) -> str:
        amc = evolution_data.get("amc", {}) if isinstance(evolution_data, dict) else {}
        scheduling = evolution_data.get("scheduling", {}) if isinstance(evolution_data, dict) else {}
        qualification = evolution_data.get("qualification", {}) if isinstance(evolution_data, dict) else {}
        lead = evolution_data.get("lead", {}) if isinstance(evolution_data, dict) else {}
        interest = lead.get("vehicle_interest", {}) if isinstance(lead, dict) else {}
        vehicle_query = amc.get("vehicle_query", {}) if isinstance(amc, dict) else {}

        # Prioridade: raw_query (texto original do lead) → summary → model → "nao informado"
        vehicle_str = (
            vehicle_query.get("raw_query")
            or interest.get("summary")
            or interest.get("model")
            or "nao informado"
        )

        trade = qualification.get("trade", {}) if isinstance(qualification, dict) else {}
        trade_str = "nao"
        if trade.get("detected"):
            trade_model = trade.get("current_vehicle_model") or ""
            trade_year = trade.get("current_vehicle_year") or ""
            trade_km = trade.get("current_vehicle_km") or ""
            parts = [p for p in [str(trade_model), str(trade_year) if trade_year else "", str(trade_km) if trade_km else ""] if p]
            trade_str = " / ".join(parts) if parts else "sim (dados incompletos)"

        negotiation = qualification.get("negotiation_method") or amc.get("negotiation_method") or "nao informado"

        scheduling_status = scheduling.get("status", "NOT_STARTED")
        preferred_slot = scheduling.get("preferred_slot") or ""
        scheduling_str = f"{scheduling_status} {preferred_slot}".strip()

        summary_lines = [
            "[Resumo de Atendimento IA - Avenida Veículos]",
            f"- Veiculo de interesse: {vehicle_str}",
            f"- Troca: {trade_str}",
            f"- Negociacao: {negotiation}",
            f"- Agendamento: {scheduling_str}",
            f"- Motivo encerramento: {reason}",
        ]
        return "\n".join(summary_lines)

    def _apply_scheduling_post_maestro(
        self,
        *,
        evolution_list: EvolutionList,
        maestro_payload: dict,
    ) -> EvolutionList:
        updated_data, changed = self.scheduling.update_post_maestro(
            current_data=evolution_list.data_json,
            maestro_payload=maestro_payload,
        )
        if not changed:
            return evolution_list
        evolution_list.version += 1
        evolution_list.data_json = updated_data
        return self.evolution_lists.save(evolution_list)

    def _run_communicator(
        self,
        conversation: Conversation,
        evolution_data: dict,
        maestro_payload: dict,
        messages: list[object],
    ):
        recent_messages = [
            {
                "author": getattr(message.author, "value", message.author),
                "content": message.content,
                "created_at": message.created_at.isoformat(),
            }
            for message in messages
        ]
        reply = self.communicator.compose_reply(
            conversation=conversation,
            evolution_data=evolution_data,
            maestro_payload=maestro_payload,
            recent_messages=recent_messages,
            full_messages=[
                {
                    "author": getattr(message.author, "value", message.author),
                    "content": message.content,
                    "created_at": message.created_at.isoformat(),
                }
                for message in messages
            ],
        )
        _COMMAND_PREFIXES = ("CMD_", "cmd_")
        raw_parts = [
            part.strip()
            for part in reply.message_parts
            if isinstance(part, str)
            and part.strip()
            and not any(part.strip().startswith(p) for p in _COMMAND_PREFIXES)
        ]
        if not raw_parts and reply.content.strip() and not any(reply.content.strip().startswith(p) for p in _COMMAND_PREFIXES):
            raw_parts = [reply.content.strip()]
        if not raw_parts:
            return [], reply

        ai_messages = []
        for part in raw_parts:
            ai_message = self.messages.create(
                conversation_id=conversation.id,
                author=MessageAuthor.AI,
                content=part,
                content_type=MessageContentType.TEXT,
            )
            self._update_context_snapshot(conversation.id, ai_message.author.value, ai_message.content, ai_message.created_at)
            ai_messages.append(ai_message)

        conversation.last_message_at = ai_messages[-1].created_at
        self.db.flush()
        return ai_messages, reply

    def _apply_communicator_flags(
        self,
        *,
        evolution_list: EvolutionList,
        asked_name: bool,
        offered_visit: bool,
        maestro_payload: dict,
    ) -> EvolutionList:
        changed = False
        amc_data = evolution_list.data_json.setdefault("amc", {})
        if asked_name and not amc_data.get("name_request_attempted"):
            amc_data["name_request_attempted"] = True
            changed = True
        if offered_visit and not amc_data.get("visit_offer_made"):
            amc_data["visit_offer_made"] = True
            changed = True

        if not changed:
            return evolution_list
        evolution_list.version += 1
        return self.evolution_lists.save(evolution_list)

    def _apply_conversation_outcome(
        self,
        *,
        conversation: Conversation,
        maestro_payload: dict,
        evolution_data: dict,
    ) -> None:
        command = maestro_payload.get("command")
        scheduling = evolution_data.get("scheduling", {})

        if command in {"CMD_ESCALAR_VENDEDOR", "CMD_ESCALAR_ATENDENTE"}:
            conversation.ai_active = False
            conversation.end_reason = ConversationEndReason.HANDOFF_HUMAN
            return

        if command == "CMD_INICIAR_AGENDAMENTO":
            conversation.ai_active = False
            conversation.end_reason = ConversationEndReason.HANDOFF_HUMAN
            return

        if command == "CMD_ENCERRAR_CONVERSA":
            conversation.ai_active = False
            if scheduling.get("status") == "CONFIRMED_MOCK":
                conversation.end_reason = ConversationEndReason.COMPLETED
            else:
                conversation.end_reason = ConversationEndReason.USER_CANCELLED
            return

        conversation.ai_active = True

    def _get_or_404(self, conversation_id: str) -> Conversation:
        conversation = self.conversations.get(conversation_id)
        if conversation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="conversation_not_found")
        return conversation

    def _serialize_conversation(self, conversation: Conversation) -> ConversationPayload:
        return ConversationPayload(
            id=conversation.id,
            state=conversation.state.value,
            ai_active=conversation.ai_active,
            channel=conversation.channel.value.lower(),
        )

    def _serialize_message(self, message) -> MessagePayload:
        return MessagePayload(
            id=message.id,
            author=message.author.value,
            content=message.content,
            created_at=message.created_at,
        )

    def _serialize_maestro(self, payload: dict | None) -> MaestroPayload | None:
        if payload is None:
            return None
        return MaestroPayload(**payload)

    def _serialize_processing(self, cycle: ProcessingCycle | None) -> ProcessingPayload | None:
        if cycle is None:
            return None
        return ProcessingPayload(
            id=cycle.id,
            status=cycle.status.value,
            score_updated=cycle.score_updated,
            list_info_updated=cycle.list_info_updated,
            maestro_ran=cycle.maestro_ran,
            created_at=cycle.created_at,
            finished_at=cycle.finished_at,
        )

    def _serialize_scheduling(self, evolution_data: dict | None) -> SchedulingPayload | None:
        if not evolution_data:
            return None
        scheduling = evolution_data.get("scheduling")
        if not isinstance(scheduling, dict):
            return None
        return SchedulingPayload(
            status=str(scheduling.get("status", "NOT_STARTED")),
            preferred_store=scheduling.get("preferred_store"),
            preferred_slot=scheduling.get("preferred_slot"),
        )

    def _serialize_diagnostics(self, conversation_id: str) -> DiagnosticsPayload:
        agent_runs = self.agent_runs.list_by_conversation(conversation_id)
        total_input_tokens = 0
        total_output_tokens = 0
        total_cost_usd = 0.0
        costs_by_agent: dict[str, AgentCostPayload] = {}
        logs: list[AgentLogPayload] = []

        for agent_run in agent_runs:
            output_snapshot = agent_run.output_snapshot or {}
            llm = output_snapshot.get("llm", {}) if isinstance(output_snapshot, dict) else {}
            input_tokens = int(llm.get("input_tokens", 0) or 0)
            output_tokens = int(llm.get("output_tokens", 0) or 0)
            estimated_cost_usd = float(llm.get("estimated_cost_usd", 0.0) or 0.0)
            model = llm.get("model")

            total_input_tokens += input_tokens
            total_output_tokens += output_tokens
            total_cost_usd += estimated_cost_usd

            cost_key = f"{agent_run.agent_name}:{model or 'unknown'}"
            if cost_key not in costs_by_agent:
                costs_by_agent[cost_key] = AgentCostPayload(
                    agent_name=agent_run.agent_name,
                    model=model,
                    input_tokens=0,
                    output_tokens=0,
                    estimated_cost_usd=0.0,
                )
            cost_entry = costs_by_agent[cost_key]
            cost_entry.input_tokens += input_tokens
            cost_entry.output_tokens += output_tokens
            cost_entry.estimated_cost_usd = round(cost_entry.estimated_cost_usd + estimated_cost_usd, 6)

            logs.append(
                AgentLogPayload(
                    id=agent_run.id,
                    agent_name=agent_run.agent_name,
                    status=agent_run.status.value,
                    prompt_version=agent_run.prompt_version,
                    latency_ms=agent_run.latency_ms,
                    created_at=agent_run.created_at,
                    model=model,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    estimated_cost_usd=round(estimated_cost_usd, 6),
                    summary=output_snapshot.get("summary") if isinstance(output_snapshot, dict) else None,
                    error=output_snapshot.get("error") if isinstance(output_snapshot, dict) else None,
                )
            )

        return DiagnosticsPayload(
            total_input_tokens=total_input_tokens,
            total_output_tokens=total_output_tokens,
            total_cost_usd=round(total_cost_usd, 6),
            costs_by_agent=list(costs_by_agent.values()),
            logs=logs,
        )

    def _build_sidebar(
        self,
        conversation: Conversation,
        message_count: int,
        evolution_data: dict | None,
    ) -> SidebarPayload:
        lead_profile = (evolution_data or {}).get("lead", {}).get("profile", {})
        lead = SidebarLeadPayload(
            name=conversation.contact.name or lead_profile.get("name"),
            phone=conversation.contact.phone or lead_profile.get("phone"),
            email=conversation.contact.email or lead_profile.get("email"),
            city=None,
            state=None,
        )
        phases = self._build_phases(conversation.state, evolution_data)
        return SidebarPayload(
            lead=lead,
            status=self._sidebar_status(conversation.state),
            journey_stage=self._journey_stage(conversation.state, evolution_data),
            phases=phases,
            interest_summary=self._interest_summary(evolution_data),
            next_steps=self._next_steps(conversation.state, evolution_data),
            stats=SidebarStatsPayload(
                message_count=message_count,
                elapsed_label=self._elapsed_label(conversation),
                channel_label=conversation.channel.value.title(),
            ),
        )

    def _build_phases(self, state: ConversationState, evolution_data: dict | None) -> list[SidebarPhasePayload]:
        amc = (evolution_data or {}).get("amc", {})
        vehicle_query = amc.get("vehicle_query", {}) if isinstance(amc, dict) else {}
        inventory = amc.get("inventory", {}) if isinstance(amc, dict) else {}
        negotiation_method = amc.get("negotiation_method") if isinstance(amc, dict) else None
        visit_interest = amc.get("visit_interest") if isinstance(amc, dict) else None

        if state == ConversationState.ENCERRADA:
            active_index = 4
            done_until = 4
        elif not vehicle_query.get("raw_query"):
            active_index = 1
            done_until = 0
        elif not negotiation_method:
            active_index = 2
            done_until = 1
        elif not inventory.get("matched_vehicles"):
            active_index = 3
            done_until = 2
        elif visit_interest is None:
            active_index = 4
            done_until = 3
        else:
            active_index = 4
            done_until = 4

        labels = [
            "Boas-vindas",
            "Veículo de interesse",
            "Método de negociação",
            "Sugestões e estoque",
            "Visita e repasse ao vendedor",
        ]
        phases: list[SidebarPhasePayload] = []
        for index, label in enumerate(labels):
            phases.append(
                SidebarPhasePayload(
                    label=label,
                    done=index <= done_until,
                    active=index == active_index and index > done_until,
                )
            )
        return phases

    def _sidebar_status(self, state: ConversationState) -> str:
        if state == ConversationState.AGENDAMENTO:
            return "pendente"
        if state == ConversationState.ENCERRADA:
            return "encerrada"
        return "em_andamento"

    def _journey_stage(self, state: ConversationState, evolution_data: dict | None) -> str:
        if state == ConversationState.ENCERRADA:
            amc = (evolution_data or {}).get("amc", {})
            if isinstance(amc, dict) and amc.get("handoff_reason") == "VISIT_ACCEPTED":
                return "Visita sinalizada ao vendedor"
            if isinstance(amc, dict) and amc.get("handoff_reason") == "VISIT_DECLINED":
                return "Encaminhamento ao vendedor"
            return "Encaminhamento comercial"
        amc = (evolution_data or {}).get("amc", {})
        vehicle_query = amc.get("vehicle_query", {}) if isinstance(amc, dict) else {}
        if not vehicle_query.get("raw_query"):
            return "Identificação do veículo"
        if not amc.get("negotiation_method"):
            return "Qualificação comercial"
        if not amc.get("visit_offer_made"):
            return "Apresentação consultiva"
        return "Condução para visita"

    def _next_steps(self, state: ConversationState, evolution_data: dict | None) -> list[str]:
        if state == ConversationState.ENCERRADA:
            amc = (evolution_data or {}).get("amc", {})
            if isinstance(amc, dict) and amc.get("handoff_reason") == "VISIT_ACCEPTED":
                return ["Vendedor sinalizado para concluir a visita"]
            if isinstance(amc, dict) and amc.get("handoff_reason") == "VISIT_DECLINED":
                return ["Lead recusou visita e foi encaminhado ao vendedor"]
            return ["Conversa encerrada"]

        amc = (evolution_data or {}).get("amc", {})
        next_steps: list[str] = []
        vehicle_query = amc.get("vehicle_query", {}) if isinstance(amc, dict) else {}
        inventory = amc.get("inventory", {}) if isinstance(amc, dict) else {}
        faq = amc.get("faq", {}) if isinstance(amc, dict) else {}
        if not vehicle_query.get("raw_query"):
            next_steps.append("Confirmar qual veículo ou perfil de carro o lead procura")
        if not amc.get("negotiation_method"):
            next_steps.append("Descobrir o método de negociação preferido")
        if vehicle_query.get("raw_query") and not inventory.get("matched_vehicles"):
            next_steps.append("Refinar busca por categoria, modelo ou faixa de preço")
        if inventory.get("matched_vehicles") and amc.get("visit_interest") is None:
            next_steps.append("Apresentar opções e conduzir para visita")
        if int(faq.get("unknown_topic_attempts", 0)) > 0:
            next_steps.append("Monitorar dúvida fora da base e escalar se houver insistência")
        if not next_steps:
            next_steps.append("Pronto para avançar o atendimento comercial")
        return next_steps

    def _interest_summary(self, evolution_data: dict | None) -> str | None:
        if not evolution_data:
            return None
        amc = evolution_data.get("amc", {})
        if isinstance(amc, dict):
            vehicle_query = amc.get("vehicle_query", {})
            parts: list[str] = []
            if vehicle_query.get("model_query"):
                parts.append(str(vehicle_query["model_query"]))
            elif vehicle_query.get("brand_query"):
                parts.append(str(vehicle_query["brand_query"]))
            elif vehicle_query.get("category_query"):
                parts.append(str(vehicle_query["category_query"]))
            elif vehicle_query.get("browse_inventory"):
                parts.append("Catálogo geral")
            if vehicle_query.get("budget_max_brl") is not None:
                parts.append(f"até R$ {int(float(vehicle_query['budget_max_brl'])):,}".replace(",", "."))
            if amc.get("negotiation_method"):
                parts.append(str(amc["negotiation_method"]))
            if parts:
                return " · ".join(parts)
        lead = evolution_data.get("lead", {})
        vehicle_interest = lead.get("vehicle_interest", {})
        summary = vehicle_interest.get("summary")
        if isinstance(summary, str) and summary.strip():
            return summary
        return None

    def _elapsed_label(self, conversation: Conversation) -> str:
        if conversation.last_message_at is None:
            return "agora"
        delta = datetime.now(timezone.utc) - conversation.last_message_at
        minutes = int(delta.total_seconds() // 60)
        if minutes <= 0:
            return "agora"
        if minutes == 1:
            return "1 min"
        return f"{minutes} min"

    def _parse_channel(self, value: str) -> ConversationChannel:
        normalized = value.strip().upper()
        mapping = {
            "WEBCHAT": ConversationChannel.WEBCHAT,
            "WHATSAPP": ConversationChannel.WHATSAPP,
            "INSTAGRAM": ConversationChannel.INSTAGRAM,
        }
        channel = mapping.get(normalized)
        if channel is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid_channel")
        return channel

    def _parse_message_author(self, value: str) -> MessageAuthor:
        normalized = value.strip().upper()
        if normalized != MessageAuthor.CLIENT.value:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid_message_author")
        return MessageAuthor.CLIENT

    def _parse_content_type(self, value: str) -> MessageContentType:
        normalized = value.strip().upper()
        if normalized != MessageContentType.TEXT.value:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid_content_type")
        return MessageContentType.TEXT
