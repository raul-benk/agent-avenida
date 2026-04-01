from __future__ import annotations

import copy
import re
import unicodedata
from typing import Any

from app.models.enums import ConversationState


class SchedulingService:
    def update_pre_maestro(
        self,
        *,
        current_data: dict[str, Any],
        conversation_state: ConversationState,
        latest_client_message: str,
    ) -> tuple[dict[str, Any], bool]:
        updated_data = copy.deepcopy(current_data)
        scheduling = updated_data.setdefault("scheduling", self._default_scheduling())
        changed = False

        scheduling_status = scheduling.get("status", "NOT_STARTED")

        # Extrai slot tanto no estado AGENDAMENTO quanto quando slots já foram oferecidos
        # (SLOTS_AVAILABLE / VISIT_ACCEPTED_PENDING_SELLER), para não depender de transição de estado prévia.
        slot_capture_active = (
            conversation_state == ConversationState.AGENDAMENTO
            or scheduling_status in {"SLOTS_AVAILABLE", "VISIT_ACCEPTED_PENDING_SELLER", "PENDING_SLOT"}
        )

        if not slot_capture_active:
            return updated_data, False

        if scheduling_status == "NOT_STARTED":
            scheduling["status"] = "PENDING_SLOT"
            changed = True

        if self._looks_like_cancellation(latest_client_message):
            if scheduling_status != "CANCELLED":
                scheduling["status"] = "CANCELLED"
                scheduling["preferred_slot"] = None
                changed = True
            return updated_data, changed

        slot = self._extract_slot(latest_client_message)
        if slot and scheduling.get("preferred_slot") != slot:
            scheduling["status"] = "SLOT_CAPTURED_MOCK"
            scheduling["preferred_slot"] = slot
            changed = True

        return updated_data, changed

    def update_post_maestro(
        self,
        *,
        current_data: dict[str, Any],
        maestro_payload: dict[str, Any],
    ) -> tuple[dict[str, Any], bool]:
        updated_data = copy.deepcopy(current_data)
        scheduling = updated_data.setdefault("scheduling", self._default_scheduling())
        journey = updated_data.get("journey", {})
        changed = False
        command = maestro_payload.get("command")

        if command == "CMD_INICIAR_AGENDAMENTO":
            if scheduling.get("status") != "VISIT_ACCEPTED_PENDING_SELLER":
                scheduling["status"] = "VISIT_ACCEPTED_PENDING_SELLER"
                changed = True

        if command == "CMD_ESCALAR_VENDEDOR" and scheduling.get("status") == "VISIT_DECLINED":
            scheduling["status"] = "VISIT_DECLINED_ESCALATED"
            changed = True

        if command == "CMD_ENCERRAR_CONVERSA" and scheduling.get("status") == "SLOT_CAPTURED_MOCK":
            scheduling["status"] = "CONFIRMED_MOCK"
            changed = True

        return updated_data, changed

    def _default_scheduling(self) -> dict[str, Any]:
        return {
            "status": "NOT_STARTED",
            "preferred_store": None,
            "preferred_slot": None,
            "available_slots": [],
        }

    def _looks_like_cancellation(self, text: str) -> bool:
        normalized = self._normalize(text)
        return any(token in normalized for token in ["cancelar", "desmarcar", "nao quero agendar"])

    def _extract_slot(self, text: str) -> str | None:
        raw = text.strip()
        if not raw:
            return None

        normalized = self._normalize(raw)
        day_tokens = [
            "segunda",
            "terca",
            "quarta",
            "quinta",
            "sexta",
            "sabado",
            "domingo",
            "amanha",
            "hoje",
        ]
        period_tokens = ["manha", "tarde", "noite"]
        has_day = any(token in normalized for token in day_tokens)
        has_period = any(token in normalized for token in period_tokens)
        has_hour = (
            re.search(r"\b\d{1,2}h(?:\d{2})?\b", normalized) is not None
            or re.search(r"\b(?:as|às)\s+\d{1,2}(?::\d{2})?\b", normalized) is not None
            or re.search(r"\b\d{1,2}:\d{2}\b", normalized) is not None
        )

        if has_day or has_period or has_hour:
            return raw
        return None

    def _normalize(self, text: str) -> str:
        ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
        return " ".join(ascii_text.lower().split())
