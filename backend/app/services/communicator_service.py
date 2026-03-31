from __future__ import annotations

import re
from pathlib import Path
from time import perf_counter
from typing import Any

from pydantic import BaseModel

from app.core.config import get_settings
from app.models.conversation import Conversation
from app.models.enums import AgentRunStatus
from app.repositories.agent_run_repository import AgentRunRepository
from app.services.openai_runner import LLMExecutionError, OpenAIRunner


class CommunicatorReply(BaseModel):
    content: str
    message_parts: list[str] = []
    tone: str
    closing_conversation: bool
    asked_name: bool = False
    offered_visit: bool = False


class CommunicatorService:
    PROMPT_VERSION = "comunicador.v1"
    RECENT_WINDOW_SIZE = 13
    INTERNAL_CODE_PATTERN = re.compile(r"\b[A-Z]{3}\d{4}\b")
    FORBIDDEN_SELLING_TOKENS = (
        "foto",
        "fotos",
        "video",
        "videos",
        "vídeo",
        "vídeos",
        "historico",
        "histórico",
        "detalhes do carro",
        "detalhes",
        "mais detalhes",
        "valor exato eu confirmo",
        "confirmo o valor",
        "te confirmo o valor",
        "confirmo aqui",
    )
    CURRENCY_FORMAT_TEMP = "__tmp_comma__"

    def __init__(self, *, agent_runs: AgentRunRepository, llm_runner: OpenAIRunner | None = None) -> None:
        self.agent_runs = agent_runs
        self.settings = get_settings()
        self.llm_runner = llm_runner or OpenAIRunner(settings=self.settings)
        self.prompt_path = Path(__file__).resolve().parents[2] / "prompts" / "comunicador" / "v1.md"

    def compose_reply(
        self,
        *,
        conversation: Conversation,
        evolution_data: dict[str, Any],
        maestro_payload: dict[str, Any],
        recent_messages: list[dict[str, Any]],
        full_messages: list[dict[str, Any]] | None = None,
    ) -> CommunicatorReply:
        started_at = perf_counter()
        history_messages = full_messages if full_messages is not None else recent_messages
        input_snapshot = {
            "conversation_state": conversation.state.value,
            "lead": evolution_data.get("lead", {}),
            "journey": evolution_data.get("journey", {}),
            "qualification": evolution_data.get("qualification", {}),
            "scheduling": evolution_data.get("scheduling", {}),
            "amc": evolution_data.get("amc", {}),
            "maestro": maestro_payload,
            "recent_messages": [
                {
                    "author": message.get("author"),
                    "content": str(message.get("content", ""))[:240],
                    "created_at": message.get("created_at"),
                }
                for message in recent_messages[: self.RECENT_WINDOW_SIZE]
            ],
            "full_messages": [
                {
                    "author": message.get("author"),
                    "content": str(message.get("content", "")),
                    "created_at": message.get("created_at"),
                }
                for message in history_messages
            ],
            "prompt_version": self.PROMPT_VERSION,
        }
        try:
            result = self.llm_runner.run_structured(
                model=self.settings.openai_model_communicator,
                system_prompt=self.prompt_path.read_text(encoding="utf-8"),
                user_payload=input_snapshot,
                response_model=CommunicatorReply,
            )
            latency_ms = int((perf_counter() - started_at) * 1000)
            reply = result.parsed
            reply = self._enforce_message_guardrails(
                reply=reply,
                maestro_payload=maestro_payload,
                evolution_data=evolution_data,
            )
            reply = self._enforce_handoff_guardrails(
                reply=reply,
                maestro_payload=maestro_payload,
            )

            if maestro_payload.get("command") == "CMD_ESCALAR_VENDEDOR" or reply.closing_conversation:
                reply.message_parts.append("🟡 *[SISTEMA]* Transação transferida para o vendedor - Detalhes internos enviados.")

            self.agent_runs.create(
                conversation_id=conversation.id,
                agent_name="Comunicador",
                prompt_version=self.PROMPT_VERSION,
                input_snapshot=input_snapshot,
                output_snapshot={
                    "result": reply.model_dump(),
                    "llm": {
                        "provider": "openai",
                        "model": result.model,
                        "response_id": result.response_id,
                        "input_tokens": result.input_tokens,
                        "output_tokens": result.output_tokens,
                        "total_tokens": result.total_tokens,
                        "estimated_cost_usd": result.estimated_cost_usd,
                    },
                    "summary": reply.content[:160],
                },
                status=AgentRunStatus.COMPLETED,
                latency_ms=latency_ms,
            )
            return reply
        except LLMExecutionError as exc:
            latency_ms = int((perf_counter() - started_at) * 1000)
            self.agent_runs.create(
                conversation_id=conversation.id,
                agent_name="Comunicador",
                prompt_version=self.PROMPT_VERSION,
                input_snapshot=input_snapshot,
                output_snapshot={
                    "error": exc.detail,
                    "llm": {"provider": "openai", "model": self.settings.openai_model_communicator},
                    "metadata": exc.metadata,
                },
                status=AgentRunStatus.FAILED,
                latency_ms=latency_ms,
            )
            raise LLMExecutionError(f"communicator_llm_failed:{exc.detail}", metadata=exc.metadata) from exc

    def _enforce_message_guardrails(
        self,
        *,
        reply: CommunicatorReply,
        maestro_payload: dict[str, Any],
        evolution_data: dict[str, Any],
    ) -> CommunicatorReply:
        command = str(maestro_payload.get("command") or "")
        if command not in {"CMD_CONSULTAR_ESTOQUE", "CMD_SUGERIR_ALTERNATIVAS"}:
            return reply

        merged_text = " ".join([reply.content, *reply.message_parts]).lower()
        mentions_forbidden_tokens = any(token in merged_text for token in self.FORBIDDEN_SELLING_TOKENS)
        mentions_internal_code = bool(self.INTERNAL_CODE_PATTERN.search(" ".join([reply.content, *reply.message_parts])))

        inventory = evolution_data.get("amc", {}).get("inventory", {}) if isinstance(evolution_data, dict) else {}
        if not isinstance(inventory, dict):
            inventory = {}
        matched_count = int(inventory.get("matched_count", 0) or 0)
        matched_vehicles = inventory.get("matched_vehicles", []) if isinstance(inventory.get("matched_vehicles"), list) else []
        has_missing_price = any(
            isinstance(vehicle, dict) and vehicle.get("price_brl") in {None, 0, 0.0, "0"}
            for vehicle in matched_vehicles
        )
        mentions_missing_price = "sem preco atualizado" in merged_text or "sem preço atualizado" in merged_text
        needs_missing_price_correction = (
            command == "CMD_CONSULTAR_ESTOQUE"
            and has_missing_price
            and not mentions_missing_price
        )

        if not mentions_forbidden_tokens and not mentions_internal_code and not needs_missing_price_correction:
            return reply

        if command == "CMD_CONSULTAR_ESTOQUE" and matched_count > 1:
            highlighted = [vehicle for vehicle in matched_vehicles if isinstance(vehicle, dict)][:2]
            if highlighted:
                highlights_text = "; ".join(self._render_vehicle_summary(vehicle) for vehicle in highlighted)
                fallback = (
                    f"Tenho opcoes no estoque que combinam com o que voce pediu: {highlights_text}. "
                    "Qual modelo voce quer seguir?"
                )
            else:
                fallback = "Tenho opcoes no estoque que combinam com o que voce pediu. Qual modelo voce quer seguir?"
        elif command == "CMD_CONSULTAR_ESTOQUE":
            highlighted = matched_vehicles[0] if matched_vehicles and isinstance(matched_vehicles[0], dict) else None
            if highlighted:
                fallback = (
                    f"Encontrei uma opcao aderente ao que voce pediu: {self._render_vehicle_summary(highlighted)}. "
                    "Quer seguir com esse modelo?"
                )
            else:
                fallback = "Encontrei uma opcao aderente ao que voce pediu. Quer seguir com esse modelo ou prefere ver alternativas?"
        else:
            fallback = "Nao apareceu o modelo exato no estoque, mas tenho alternativas aderentes. Qual opcao voce quer seguir?"

        reply.content = fallback
        reply.message_parts = [fallback]
        reply.tone = "consultivo"
        return reply

    def _enforce_handoff_guardrails(
        self,
        *,
        reply: CommunicatorReply,
        maestro_payload: dict[str, Any],
    ) -> CommunicatorReply:
        command = str(maestro_payload.get("command") or "")
        if command != "CMD_ESCALAR_VENDEDOR":
            return reply

        merged_text = " ".join([reply.content, *reply.message_parts]).lower()
        asks_question = "?" in merged_text
        asks_name = any(
            token in merged_text
            for token in (
                "nome",
                "nome completo",
                "seu nome",
            )
        )

        if not asks_question and not asks_name:
            return reply

        fallback = "Perfeito, vou te encaminhar agora para um especialista da AMC Veiculos para seguir com a proposta."
        reply.content = fallback
        reply.message_parts = [fallback]
        reply.tone = "consultivo"
        reply.asked_name = False
        return reply

    def _render_vehicle_summary(self, vehicle: dict[str, Any]) -> str:
        title = str(vehicle.get("title") or "").strip()
        version = str(vehicle.get("version") or "").strip()
        year = str(vehicle.get("year") or "").strip()
        color = str(vehicle.get("color") or "").strip()
        km_value = vehicle.get("km")
        price_value = vehicle.get("price_brl")

        if version and title and title.lower() not in version.lower():
            model_label = f"{title} {version}".strip()
        else:
            model_label = version or title or "veiculo"

        details: list[str] = []
        if year:
            details.append(f"ano {year}")
        if color:
            details.append(f"cor {color.lower()}")
        if isinstance(km_value, (int, float)) and int(km_value) > 0:
            details.append(f"{int(km_value):,}".replace(",", ".") + " km")

        if isinstance(price_value, (int, float)) and float(price_value) > 0:
            details.append(f"por {self._format_brl(float(price_value))}")
        else:
            details.append("sem preco atualizado no momento")

        if details:
            return f"{model_label}, " + ", ".join(details)
        return model_label

    def _format_brl(self, value: float) -> str:
        formatted = f"R$ {value:,.2f}"
        return formatted.replace(",", self.CURRENCY_FORMAT_TEMP).replace(".", ",").replace(self.CURRENCY_FORMAT_TEMP, ".")
