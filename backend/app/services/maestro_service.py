from __future__ import annotations

import json
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

from pydantic import BaseModel

from app.core.config import get_settings
from app.models.conversation import Conversation
from app.models.enums import AgentRunStatus, ConversationState
from app.repositories.agent_run_repository import AgentRunRepository
from app.repositories.maestro_output_repository import MaestroOutputRepository
from app.services.openai_runner import LLMExecutionError, OpenAIRunner


class MaestroDecision(BaseModel):
    command: Literal[
        "CMD_CONTINUAR_CONVERSA",
        "CMD_RESPONDER_FAQ",
        "CMD_CONSULTAR_ESTOQUE",
        "CMD_SUGERIR_ALTERNATIVAS",
        "CMD_INICIAR_AGENDAMENTO",
        "CMD_ESCALAR_VENDEDOR",
        "CMD_ENCERRAR_CONVERSA",
    ]
    reason: str
    next_state: Literal["ATENDIMENTO", "AGENDAMENTO", "ENCERRADA"]
    missing_fields: list[str]
    response_brief: str | None
    confidence: float


class MaestroService:
    PROMPT_VERSION = "maestro.v1"
    RECENT_WINDOW_SIZE = 13
    ALLOWED_COMMANDS = [
        "CMD_CONTINUAR_CONVERSA",
        "CMD_RESPONDER_FAQ",
        "CMD_CONSULTAR_ESTOQUE",
        "CMD_SUGERIR_ALTERNATIVAS",
        "CMD_INICIAR_AGENDAMENTO",
        "CMD_ESCALAR_VENDEDOR",
        "CMD_ENCERRAR_CONVERSA",
    ]

    def __init__(
        self,
        *,
        maestro_outputs: MaestroOutputRepository,
        agent_runs: AgentRunRepository,
        llm_runner: OpenAIRunner | None = None,
    ) -> None:
        self.maestro_outputs = maestro_outputs
        self.agent_runs = agent_runs
        self.settings = get_settings()
        self.llm_runner = llm_runner or OpenAIRunner(settings=self.settings)
        self.prompt_path = Path(__file__).resolve().parents[2] / "prompts" / "maestro" / "v1.md"

    def decide(
        self,
        *,
        conversation: Conversation,
        evolution_data: dict[str, Any],
        recent_messages: list[dict[str, Any]],
        full_messages: list[dict[str, Any]] | None = None,
        cycle_id: str | None = None,
    ) -> MaestroDecision:
        started_at = perf_counter()
        input_snapshot = self._build_input_snapshot(
            cycle_id=cycle_id,
            conversation_state=conversation.state.value,
            evolution_data=evolution_data,
            recent_messages=recent_messages,
            full_messages=full_messages,
        )
        try:
            result = self.llm_runner.run_structured(
                model=self.settings.openai_model_maestro,
                system_prompt=self.prompt_path.read_text(encoding="utf-8"),
                user_payload=input_snapshot,
                response_model=MaestroDecision,
            )
            latency_ms = int((perf_counter() - started_at) * 1000)
            decision = self._enforce_inventory_first_rule(result.parsed, evolution_data=evolution_data)
            decision = self._enforce_trade_handoff_rule(decision, evolution_data=evolution_data)
            payload = decision.model_dump()
            self.maestro_outputs.create(
                conversation_id=conversation.id,
                cycle_id=cycle_id,
                command=decision.command,
                payload_json=payload,
                raw_output=json.dumps(payload, ensure_ascii=False),
            )
            self.agent_runs.create(
                conversation_id=conversation.id,
                agent_name="Maestro",
                prompt_version=self.PROMPT_VERSION,
                input_snapshot=input_snapshot,
                output_snapshot={
                    "result": payload,
                    "llm": {
                        "provider": "openai",
                        "model": result.model,
                        "response_id": result.response_id,
                        "input_tokens": result.input_tokens,
                        "output_tokens": result.output_tokens,
                        "total_tokens": result.total_tokens,
                        "estimated_cost_usd": result.estimated_cost_usd,
                    },
                    "summary": decision.reason,
                },
                status=AgentRunStatus.COMPLETED,
                latency_ms=latency_ms,
            )
        except LLMExecutionError as exc:
            latency_ms = int((perf_counter() - started_at) * 1000)
            self.agent_runs.create(
                conversation_id=conversation.id,
                agent_name="Maestro",
                prompt_version=self.PROMPT_VERSION,
                input_snapshot=input_snapshot,
                output_snapshot={
                    "error": exc.detail,
                    "llm": {"provider": "openai", "model": self.settings.openai_model_maestro},
                    "metadata": exc.metadata,
                },
                status=AgentRunStatus.FAILED,
                latency_ms=latency_ms,
            )
            raise LLMExecutionError(f"maestro_llm_failed:{exc.detail}", metadata=exc.metadata) from exc

        if decision.next_state != conversation.state.value:
            conversation.state = ConversationState(decision.next_state)

        return decision

    def _enforce_inventory_first_rule(
        self,
        decision: MaestroDecision,
        *,
        evolution_data: dict[str, Any],
    ) -> MaestroDecision:
        amc = evolution_data.get("amc", {}) if isinstance(evolution_data, dict) else {}
        if not isinstance(amc, dict):
            return decision

        query_raw = str(amc.get("vehicle_query", {}).get("raw_query") or "").strip()
        if not query_raw:
            return decision

        query_handled = str(amc.get("inventory_query_handled") or "").strip()
        if query_handled == query_raw:
            return decision

        if decision.command in {"CMD_CONSULTAR_ESTOQUE", "CMD_SUGERIR_ALTERNATIVAS", "CMD_ENCERRAR_CONVERSA"}:
            return decision

        inventory = amc.get("inventory", {})
        if not isinstance(inventory, dict):
            return decision

        matched_count = int(inventory.get("matched_count", 0) or 0)
        has_exact = bool(inventory.get("exact_match_found"))
        has_suggestions = bool(inventory.get("matched_vehicles")) or matched_count > 0

        if not has_exact and not has_suggestions:
            return decision

        forced_command = "CMD_CONSULTAR_ESTOQUE" if has_exact else "CMD_SUGERIR_ALTERNATIVAS"
        forced_brief = (
            "Apresente as opcoes encontradas e confirme qual modelo o lead quer seguir antes de perguntar negociacao."
        )
        if forced_command == "CMD_SUGERIR_ALTERNATIVAS":
            forced_brief = (
                "Explique que o modelo exato nao apareceu e apresente alternativas aderentes, confirmando qual opcao o lead prefere."
            )

        return MaestroDecision(
            command=forced_command,
            reason=f"Regra inventory-first: consulta para '{query_raw}' ainda nao foi apresentada ao lead.",
            next_state=decision.next_state,
            missing_fields=decision.missing_fields,
            response_brief=forced_brief,
            confidence=min(decision.confidence, 0.88),
        )

    def _enforce_trade_handoff_rule(
        self,
        decision: MaestroDecision,
        *,
        evolution_data: dict[str, Any],
    ) -> MaestroDecision:
        if decision.command in {"CMD_ESCALAR_VENDEDOR", "CMD_ENCERRAR_CONVERSA"}:
            return decision

        amc = evolution_data.get("amc", {}) if isinstance(evolution_data, dict) else {}
        qualification = evolution_data.get("qualification", {}) if isinstance(evolution_data, dict) else {}
        if not isinstance(amc, dict) or not isinstance(qualification, dict):
            return decision

        trade = qualification.get("trade", {})
        if not isinstance(trade, dict):
            return decision

        trade_detected = bool(trade.get("detected"))
        trade_missing_fields = trade.get("missing_fields", [])
        trade_fully_qualified = trade_detected and not trade_missing_fields
        handoff_ready = bool(amc.get("ready_for_handoff")) and str(amc.get("handoff_reason") or "") == "TRADE_QUALIFIED"

        if not trade_fully_qualified and not handoff_ready:
            return decision

        return MaestroDecision(
            command="CMD_ESCALAR_VENDEDOR",
            reason="Regra trade-qualified: dados de troca completos; escalar para vendedor sem pedir nome ou nova confirmacao.",
            next_state=decision.next_state,
            missing_fields=[],
            response_brief=(
                "Confirme que os dados da troca foram recebidos e transfira imediatamente para um especialista, "
                "sem perguntar nome ou repetir qualificacao."
            ),
            confidence=min(decision.confidence, 0.9),
        )

    def get_latest_payload(self, conversation_id: str) -> dict[str, Any] | None:
        latest = self.maestro_outputs.get_latest(conversation_id)
        if latest is None:
            return None
        return latest.payload_json

    def _build_input_snapshot(
        self,
        *,
        cycle_id: str | None,
        conversation_state: str,
        evolution_data: dict[str, Any],
        recent_messages: list[dict[str, Any]],
        full_messages: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        history_messages = full_messages if full_messages is not None else recent_messages
        return {
            "cycle_id": cycle_id,
            "conversation_state": conversation_state,
            "allowed_commands": self.ALLOWED_COMMANDS,
            "allowed_next_states": [state.value for state in ConversationState],
            "lead": evolution_data.get("lead", {}),
            "journey": evolution_data.get("journey", {}),
            "qualification": evolution_data.get("qualification", {}),
            "scheduling": evolution_data.get("scheduling", {}),
            "amc": evolution_data.get("amc", {}),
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
