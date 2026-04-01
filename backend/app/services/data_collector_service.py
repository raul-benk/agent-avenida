from __future__ import annotations

import copy
import json
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.services.amc_knowledge_service import AMCKnowledgeService


class DataCollectorService:
    def __init__(self) -> None:
        self.base_path = Path(__file__).resolve().parents[2] / "chunks"
        self.templates_path = self.base_path / "templates"
        self.amc = AMCKnowledgeService()

    def build_initial_state(self) -> tuple[dict[str, Any], list[str]]:
        initial_state = copy.deepcopy(self._load_schema())
        active_chunks = copy.deepcopy(initial_state.get("active_chunks", ["00_cliente_base"]))
        initial_state["metadata"]["updated_at"] = datetime.now(timezone.utc).isoformat()
        return initial_state, active_chunks

    def update_from_messages(
        self,
        *,
        current_data: Mapping[str, Any],
        current_active_chunks: Sequence[str],
        messages: Sequence[object],
    ) -> tuple[dict[str, Any], list[str]]:
        updated_data = copy.deepcopy(dict(current_data))
        active_chunks = list(dict.fromkeys([*current_active_chunks, "00_cliente_base", "amc_context"]))
        if not active_chunks:
            active_chunks = ["00_cliente_base", "amc_context"]

        client_text = self._join_client_messages(messages)
        client_messages = self._list_client_messages(messages)
        amc_state = updated_data.setdefault("amc", self.amc.default_state())
        self._ensure_amc_defaults(updated_data, amc_state)

        if not client_text:
            updated_data["active_chunks"] = active_chunks
            updated_data["metadata"]["updated_at"] = datetime.now(timezone.utc).isoformat()
            return updated_data, active_chunks

        latest_client_message = self._latest_client_message(messages) or client_text
        lead = updated_data.setdefault("lead", {})
        profile = lead.setdefault("profile", {})
        interest = lead.setdefault("vehicle_interest", {})
        qualification = updated_data.setdefault("qualification", {})
        journey = updated_data.setdefault("journey", {})
        scheduling = updated_data.setdefault("scheduling", {})
        trade = qualification.setdefault("trade", {})
        faq_state = amc_state.setdefault("faq", {})
        inventory_state = amc_state.setdefault("inventory", {})
        query_state = amc_state.setdefault("vehicle_query", {})

        for client_message in client_messages:
            trade_data = self.amc.extract_trade_details(client_message, previous_trade=trade)
            if trade_data.get("detected"):
                trade.update(trade_data)

        if trade.get("detected"):
            if not trade.get("trade_in_expected"):
                trade["trade_in_expected"] = "TO_ASSESS"
            if trade.get("documentation_status"):
                trade["documentation_ready"] = trade["documentation_status"] == "EM_DIA"

        extracted_name = self.amc.extract_name(client_text)
        if extracted_name and not profile.get("name"):
            profile["name"] = extracted_name

        negotiation_method = self.amc.extract_negotiation_method(client_text) or amc_state.get("negotiation_method")
        if trade.get("detected"):
            negotiation_method = "Troca"
        if negotiation_method:
            amc_state["negotiation_method"] = negotiation_method
            qualification["negotiation_method"] = negotiation_method

        visit_interest = self.amc.infer_visit_interest(client_text) or amc_state.get("visit_interest")
        visit_mode = self.amc.infer_visit_mode(client_text) or amc_state.get("visit_mode")
        if visit_interest:
            amc_state["visit_interest"] = visit_interest
            journey["aceita_visita"] = visit_interest == "ACCEPTED"
            if visit_interest == "ACCEPTED":
                scheduling["status"] = "VISIT_ACCEPTED_PENDING_SELLER"
            elif scheduling.get("status") in {None, "NOT_STARTED"}:
                scheduling["status"] = "VISIT_DECLINED"
        if visit_mode:
            amc_state["visit_mode"] = visit_mode

        previous_query_raw = query_state.get("raw_query")
        query_data = self.amc.infer_vehicle_query(client_text, previous_query=query_state)
        amc_state["vehicle_query"] = query_data
        if query_data.get("raw_query") != previous_query_raw:
            amc_state["inventory_query_handled"] = None
        inventory_data = self.amc.search_inventory(
            model_query=query_data.get("model_query"),
            brand_query=query_data.get("brand_query"),
            category_query=query_data.get("category_query"),
            budget_max_brl=query_data.get("budget_max_brl"),
            browse_inventory=bool(query_data.get("browse_inventory")),
        )
        amc_state["inventory"] = inventory_data

        faq_matches = self.amc.search_faq(latest_client_message)
        faq_state["matched_count"] = len(faq_matches)
        faq_state["matched_entries"] = faq_matches

        if self.amc.should_mark_unknown_topic(
            latest_client_message,
            faq_matches=faq_matches,
            inventory_matches=inventory_data.get("matched_vehicles", []),
        ) and faq_state.get("last_unanswered_question") != latest_client_message:
            faq_state["unknown_topic_attempts"] = int(faq_state.get("unknown_topic_attempts", 0)) + 1
            faq_state["last_unanswered_question"] = latest_client_message

        if negotiation_method == "Troca":
            journey["intencao"] = "Troca"
        elif query_data.get("raw_query") or negotiation_method:
            journey["intencao"] = "Compra"

        profile.setdefault("phone", None)
        profile.setdefault("email", None)
        interest["category"] = query_data.get("category_query")
        interest["model"] = query_data.get("model_query") or query_data.get("brand_query")
        interest["budget"] = query_data.get("budget_max_brl")
        interest["summary"] = self._build_interest_summary(
            query_data=query_data,
            negotiation_method=negotiation_method,
            inventory_data=inventory_data,
        )

        essential_collected = bool(query_data.get("raw_query")) and bool(negotiation_method)
        visit_interest_value = amc_state.get("visit_interest")
        trade_fully_qualified = (
            negotiation_method == "Troca"
            and trade.get("detected")
            and not trade.get("missing_fields")
        )

        # Handoff só acontece APÓS o lead responder ao CTA triplo (visit_interest preenchido)
        # ou por insistência fora do escopo. Trade qualificado sem CTA ainda precisa do CTA triplo.
        if trade_fully_qualified and visit_interest_value == "DECLINED":
            amc_state["ready_for_handoff"] = True
            amc_state["handoff_reason"] = "TRADE_QUALIFIED"
        elif trade_fully_qualified and visit_interest_value == "ACCEPTED":
            amc_state["ready_for_handoff"] = True
            amc_state["handoff_reason"] = "VISIT_ACCEPTED"
        elif essential_collected and visit_interest_value == "ACCEPTED":
            amc_state["ready_for_handoff"] = True
            amc_state["handoff_reason"] = "VISIT_ACCEPTED"
        elif essential_collected and visit_interest_value == "DECLINED":
            amc_state["ready_for_handoff"] = True
            amc_state["handoff_reason"] = "VISIT_DECLINED"
        elif int(faq_state.get("unknown_topic_attempts", 0)) >= 2:
            amc_state["ready_for_handoff"] = True
            amc_state["handoff_reason"] = "OUT_OF_SCOPE_INSISTENCE"
        else:
            amc_state["ready_for_handoff"] = False
            amc_state["handoff_reason"] = None

        updated_data["active_chunks"] = active_chunks
        updated_data.setdefault("metadata", {})
        updated_data["metadata"]["last_chunk_added"] = active_chunks[-1] if active_chunks else "00_cliente_base"
        updated_data["metadata"]["updated_at"] = datetime.now(timezone.utc).isoformat()

        return updated_data, active_chunks

    def _ensure_amc_defaults(self, updated_data: dict[str, Any], amc_state: dict[str, Any]) -> None:
        lead = updated_data.setdefault("lead", {})
        profile = lead.setdefault("profile", {})
        vehicle_interest = lead.setdefault("vehicle_interest", {})
        qualification = updated_data.setdefault("qualification", {})
        updated_data.setdefault("journey", {})
        updated_data.setdefault(
            "scheduling",
            {"status": "NOT_STARTED", "preferred_store": None, "preferred_slot": None, "available_slots": []},
        )

        profile.setdefault("name", None)
        profile.setdefault("phone", None)
        profile.setdefault("email", None)
        vehicle_interest.setdefault("category", None)
        vehicle_interest.setdefault("model", None)
        vehicle_interest.setdefault("budget", None)
        vehicle_interest.setdefault("summary", None)
        qualification.setdefault("negotiation_method", None)
        trade = qualification.setdefault("trade", {})
        trade.setdefault("detected", False)
        trade.setdefault("current_vehicle", None)
        trade.setdefault("current_vehicle_model", None)
        trade.setdefault("current_vehicle_year", None)
        trade.setdefault("current_vehicle_km", None)
        trade.setdefault("mechanical_condition", None)
        trade.setdefault("body_condition", None)
        trade.setdefault("documentation_status", None)
        trade.setdefault("missing_fields", [])
        trade.setdefault("trade_in_expected", None)
        trade.setdefault("documentation_ready", None)

        defaults = self.amc.default_state()
        for key, value in defaults.items():
            amc_state.setdefault(key, copy.deepcopy(value))

    def _build_interest_summary(
        self,
        *,
        query_data: Mapping[str, Any],
        negotiation_method: str | None,
        inventory_data: Mapping[str, Any],
    ) -> str | None:
        summary_parts: list[str] = []
        if query_data.get("model_query"):
            summary_parts.append(str(query_data["model_query"]))
        elif query_data.get("brand_query"):
            summary_parts.append(str(query_data["brand_query"]))
        elif query_data.get("category_query"):
            summary_parts.append(str(query_data["category_query"]))
        elif query_data.get("browse_inventory"):
            summary_parts.append("Catálogo geral")
        if query_data.get("budget_max_brl") is not None:
            summary_parts.append(f"ate R$ {int(float(query_data['budget_max_brl'])):,}".replace(",", "."))
        if negotiation_method:
            summary_parts.append(str(negotiation_method))
        if inventory_data.get("matched_count"):
            summary_parts.append(f"{inventory_data['matched_count']} opcoes encontradas")

        if not summary_parts:
            return None
        return " · ".join(summary_parts)

    def _join_client_messages(self, messages: Sequence[object]) -> str:
        contents: list[str] = []
        for message in messages:
            author = self._extract_field(message, "author")
            content = self._extract_field(message, "content")
            if author is None or content is None:
                continue
            if hasattr(author, "value"):
                author = author.value
            if self._normalize(str(author)) != "client":
                continue
            if str(content).strip():
                contents.append(str(content))
        return "\n".join(contents)

    def _latest_client_message(self, messages: Sequence[object]) -> str | None:
        for message in reversed(messages):
            author = self._extract_field(message, "author")
            content = self._extract_field(message, "content")
            if author is None or content is None:
                continue
            if hasattr(author, "value"):
                author = author.value
            if self._normalize(str(author)) == "client" and str(content).strip():
                return str(content).strip()
        return None

    def _list_client_messages(self, messages: Sequence[object]) -> list[str]:
        client_messages: list[str] = []
        for message in messages:
            author = self._extract_field(message, "author")
            content = self._extract_field(message, "content")
            if author is None or content is None:
                continue
            if hasattr(author, "value"):
                author = author.value
            normalized_author = self._normalize(str(author))
            if normalized_author != "client":
                continue
            message_content = str(content).strip()
            if message_content:
                client_messages.append(message_content)
        return client_messages

    def _extract_field(self, source: object, field_name: str) -> Any:
        if isinstance(source, Mapping):
            return source.get(field_name)
        return getattr(source, field_name, None)

    def _normalize(self, text: str) -> str:
        ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
        return " ".join(ascii_text.lower().split())

    @lru_cache
    def _load_schema(self) -> dict[str, Any]:
        with (self.base_path / "schema_lista_evolutiva.json").open("r", encoding="utf-8") as file:
            return json.load(file)
