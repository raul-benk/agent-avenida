from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
import re
import unicodedata
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.config import get_settings

logger = logging.getLogger(__name__)

GHL_BASE_URL = "https://services.leadconnectorhq.com"


class GHLRequestError(RuntimeError):
    def __init__(self, status_code: int, body: str) -> None:
        super().__init__(f"ghl_request_failed:{status_code}")
        self.status_code = status_code
        self.body = body


class GHLClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.token = settings.ghl_pit_token
        self.location_id = settings.ghl_location_id

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Version": "2021-07-28",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (compatible; ghl-agent/1.0)",
        }

    def _get(self, url: str) -> dict:
        req = urllib.request.Request(url, headers=self._headers())
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())

    def _get_json_path(self, *, path: str, params: dict | None = None) -> dict:
        query = ""
        if params:
            query = "?" + urllib.parse.urlencode(params)
        return self._get(f"{GHL_BASE_URL}{path}{query}")

    def _request_json(self, *, method: str, path: str, payload: dict | None = None) -> dict:
        url = f"{GHL_BASE_URL}{path}"
        body = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=self._headers(), method=method)
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = resp.read()
                if not raw:
                    return {}
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            body_text = exc.read().decode("utf-8", errors="replace")
            raise GHLRequestError(exc.code, body_text) from exc

    def _looks_like_duplicate_workflow_error(self, body: str) -> bool:
        normalized = " ".join(body.lower().split())
        duplicate_tokens = (
            "already in workflow",
            "already exists",
            "contact already in workflow",
            "already added",
            "duplicate",
        )
        return any(token in normalized for token in duplicate_tokens)

    # ------------------------------------------------------------------
    # Conversations
    # ------------------------------------------------------------------

    def list_conversations(self, contact_id: str) -> list[dict]:
        """Retorna todas as conversas de um contato, ordenadas mais recente primeiro."""
        params = urllib.parse.urlencode({
            "contactId": contact_id,
            "locationId": self.location_id,
        })
        url = f"{GHL_BASE_URL}/conversations/search?{params}"
        try:
            data = self._get(url)
            return data.get("conversations", [])
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            logger.error("GHL list_conversations %s → %s %s", contact_id, e.code, body)
            return []
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            logger.error("GHL list_conversations %s → network error: %s", contact_id, e)
            return []

    def search_conversation(self, contact_id: str) -> str | None:
        """Retorna o conversationId mais recente para um contato."""
        conversations = self.list_conversations(contact_id)
        return conversations[0].get("id") if conversations else None

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------

    def get_conversation_messages(self, conversation_id: str) -> list[dict]:
        """
        Retorna todas as mensagens de uma conversa via
        GET /conversations/:conversationId/messages.
        Lida com paginação automaticamente.
        """
        all_messages: list[dict] = []
        last_message_id: str | None = None

        while True:
            params: dict = {}
            if last_message_id:
                params["lastMessageId"] = last_message_id

            qs = ("?" + urllib.parse.urlencode(params)) if params else ""
            url = f"{GHL_BASE_URL}/conversations/{conversation_id}/messages{qs}"

            try:
                data = self._get(url)
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="replace")
                logger.error("GHL get_messages %s → %s %s", conversation_id, e.code, body)
                break
            except (urllib.error.URLError, OSError, TimeoutError) as e:
                logger.error("GHL get_messages %s → network error: %s", conversation_id, e)
                break

            # A resposta pode ser { messages: { messages: [...], nextPage, lastMessageId } }
            # ou { messages: [...] } — normaliza os dois formatos
            raw = data.get("messages", data)
            if isinstance(raw, dict):
                page = raw.get("messages", [])
                has_next = raw.get("nextPage", False)
                last_message_id = raw.get("lastMessageId")
            else:
                page = raw
                has_next = False

            all_messages.extend(page)

            if not has_next or not last_message_id:
                break

        return all_messages

    def get_all_messages_for_contact(self, contact_id: str) -> list[dict]:
        """
        Busca mensagens de TODOS os conversations do contato,
        mescla e ordena de mais antigo para mais recente.
        """
        conversations = self.list_conversations(contact_id)
        all_messages: list[dict] = []

        for conv in conversations:
            conv_id = conv.get("id")
            if not conv_id:
                continue
            messages = self.get_conversation_messages(conv_id)
            # Marca de qual conversa veio (útil para debug)
            for msg in messages:
                msg["_ghl_conversation_id"] = conv_id
            all_messages.extend(messages)

        # Ordena por data: mais antigo → mais recente
        def _ts(msg: dict) -> str:
            return msg.get("dateAdded") or msg.get("createdAt") or msg.get("date") or ""

        all_messages.sort(key=_ts)
        return all_messages

    # ------------------------------------------------------------------
    # Send
    # ------------------------------------------------------------------

    def send_message(
        self,
        conversation_id: str,
        contact_id: str,
        message: str,
        message_type: str = "SMS",
    ) -> dict:
        url = f"{GHL_BASE_URL}/conversations/messages"
        payload = json.dumps({
            "type": message_type,
            "conversationId": conversation_id,
            "contactId": contact_id,
            "message": message,
        }).encode("utf-8")
        req = urllib.request.Request(
            url, data=payload, headers=self._headers(), method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            logger.error("GHL send_message → %s %s", e.code, body)
            raise
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            logger.error("GHL send_message → network error: %s", e)
            raise

    # ------------------------------------------------------------------
    # Workflows / Notes
    # ------------------------------------------------------------------

    def add_contact_to_workflow(self, *, contact_id: str, workflow_id: str) -> dict:
        path = f"/contacts/{contact_id}/workflow/{workflow_id}"
        try:
            response = self._request_json(method="POST", path=path)
            return {"ok": True, "already_in_workflow": False, "response": response}
        except GHLRequestError as exc:
            if self._looks_like_duplicate_workflow_error(exc.body):
                logger.info(
                    "GHL add_contact_to_workflow duplicate treated as success: contact=%s workflow=%s",
                    contact_id,
                    workflow_id,
                )
                return {"ok": True, "already_in_workflow": True, "response": {"message": "already_in_workflow"}}
            logger.error(
                "GHL add_contact_to_workflow failed contact=%s workflow=%s status=%s body=%s",
                contact_id,
                workflow_id,
                exc.status_code,
                exc.body,
            )
            raise

    def create_contact_note(self, *, contact_id: str, body: str) -> dict:
        path = f"/contacts/{contact_id}/notes"
        payload = {"body": body}
        try:
            return self._request_json(method="POST", path=path, payload=payload)
        except GHLRequestError as exc:
            logger.error(
                "GHL create_contact_note failed contact=%s status=%s body=%s",
                contact_id,
                exc.status_code,
                exc.body,
            )
            raise

    # ------------------------------------------------------------------
    # Appointments
    # ------------------------------------------------------------------

    def create_appointment(
        self,
        *,
        location_id: str,
        calendar_id: str,
        contact_id: str,
        start_time_iso: str,
        timezone: str,
        title: str,
    ) -> dict:
        # Doc reference:
        # POST /calendars/events/appointments
        path = "/calendars/events/appointments"
        payload = {
            "locationId": location_id,
            "calendarId": calendar_id,
            "contactId": contact_id,
            "title": title,
            "appointmentStatus": "confirmed",
            "startTime": start_time_iso,
            "selectedTimezone": timezone,
        }
        try:
            return self._request_json(method="POST", path=path, payload=payload)
        except GHLRequestError as exc:
            logger.error(
                "GHL create_appointment failed contact=%s calendar=%s start=%s status=%s body=%s",
                contact_id,
                calendar_id,
                start_time_iso,
                exc.status_code,
                exc.body,
            )
            raise

    def get_calendar_free_slots(
        self,
        *,
        calendar_id: str,
        start_date: str,
        end_date: str,
        timezone: str,
    ) -> list[str]:
        path = f"/calendars/{calendar_id}/free-slots"
        # API requires Unix timestamps in milliseconds (integers), not ISO strings.
        # locationId must NOT be sent — the endpoint does not accept it.
        def _to_epoch_ms(date_str: str) -> int:
            from datetime import date as _date
            d = _date.fromisoformat(date_str)
            return int(datetime(d.year, d.month, d.day, tzinfo=ZoneInfo(timezone)).timestamp() * 1000)

        params = {
            "startDate": _to_epoch_ms(start_date),
            "endDate": _to_epoch_ms(end_date),
            "timezone": timezone,
        }
        try:
            data = self._get_json_path(path=path, params=params)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            logger.error("GHL get_calendar_free_slots %s -> %s %s", calendar_id, e.code, body)
            return []
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            logger.error("GHL get_calendar_free_slots %s -> network error: %s", calendar_id, e)
            return []

        slots = self._extract_slot_values(data)
        deduped = list(dict.fromkeys(slot for slot in slots if slot))
        return deduped

    def _extract_slot_values(self, payload: object) -> list[str]:
        if isinstance(payload, list):
            values: list[str] = []
            for item in payload:
                values.extend(self._extract_slot_values(item))
            return values

        if isinstance(payload, dict):
            values: list[str] = []
            # Known scalar slot keys
            for key in ("startTime", "start", "slot", "dateTime", "date"):
                raw = payload.get(key)
                if isinstance(raw, str) and raw.strip():
                    values.append(raw.strip())
            # Known collection keys
            for key in ("slots", "freeSlots", "availableSlots", "data", "times", "events"):
                if key in payload:
                    values.extend(self._extract_slot_values(payload[key]))
            # Fallback: GHL returns date-keyed dicts like {"2026-04-02": {"slots": [...]}, ...}
            # Recurse into any value that is a dict or list not already covered above
            known_keys = {
                "startTime", "start", "slot", "dateTime", "date",
                "slots", "freeSlots", "availableSlots", "data", "times", "events",
                "traceId", "requestId",
            }
            for key, val in payload.items():
                if key not in known_keys and isinstance(val, (dict, list)):
                    values.extend(self._extract_slot_values(val))
            return values

        if isinstance(payload, str) and payload.strip():
            return [payload.strip()]
        return []

    @staticmethod
    def parse_slot_to_iso(slot: str, *, timezone_name: str) -> str | None:
        # Accepts a conservative set of formats:
        # - 2026-04-10 14:30
        # - 2026-04-10T14:30
        # - 10/04/2026 14:30
        # - 10/04 14:30 (uses current year)
        raw = slot.strip()
        if not raw:
            return None

        formats = ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%d/%m/%Y %H:%M")
        for fmt in formats:
            try:
                dt = datetime.strptime(raw, fmt).replace(tzinfo=ZoneInfo(timezone_name))
                return dt.isoformat()
            except ValueError:
                continue

        try:
            day_month, hm = raw.split(" ", 1)
            day, month = day_month.split("/")
            hour, minute = hm.replace("h", ":").split(":", 1)
            current_year = datetime.now().year
            dt = datetime(
                year=current_year,
                month=int(month),
                day=int(day),
                hour=int(hour),
                minute=int(minute),
            ).replace(tzinfo=ZoneInfo(timezone_name))
            return dt.isoformat()
        except Exception:
            pass

        # Linguagem natural: "amanhã às 14", "hoje às 10h", "segunda às 9h30", etc.
        return GHLClient._parse_natural_language_slot(raw, timezone_name=timezone_name)

    @staticmethod
    def _parse_natural_language_slot(text: str, *, timezone_name: str) -> str | None:
        """Converte expressões naturais em ISO timestamp. Ex: 'amanhã às 14h30' → '2026-04-02T14:30:00-03:00'."""
        def _normalize(s: str) -> str:
            return " ".join(
                unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower().split()
            )

        normalized = _normalize(text)

        # Extrai hora — aceita "14h", "14h30", "às 14", "as 14:30", "14:30"
        hour_match = (
            re.search(r"\b(\d{1,2})h(\d{2})?\b", normalized)
            or re.search(r"\b(?:as|as)\s+(\d{1,2})(?::(\d{2}))?\b", normalized)
            or re.search(r"\b(\d{1,2}):(\d{2})\b", normalized)
        )
        if not hour_match:
            logger.info("Unable to parse slot '%s' in timezone %s", text, timezone_name)
            return None

        hour = int(hour_match.group(1))
        minute = int(hour_match.group(2) or 0)

        # Determina a data base
        day_map = {
            "hoje": 0,
            "amanha": 1,
            "segunda": None,
            "terca": None,
            "quarta": None,
            "quinta": None,
            "sexta": None,
            "sabado": None,
            "domingo": None,
        }
        weekday_map = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6}

        now = datetime.now(tz=ZoneInfo(timezone_name))
        base_date = None

        for token, delta in day_map.items():
            if token in normalized:
                if delta is not None:
                    base_date = (now + timedelta(days=delta)).date()
                else:
                    # Próximo dia da semana
                    target_wd = weekday_map[token]
                    current_wd = now.weekday()
                    days_ahead = (target_wd - current_wd) % 7 or 7
                    base_date = (now + timedelta(days=days_ahead)).date()
                break

        if base_date is None:
            logger.info("Unable to parse slot '%s' in timezone %s", text, timezone_name)
            return None

        try:
            dt = datetime(
                year=base_date.year,
                month=base_date.month,
                day=base_date.day,
                hour=hour,
                minute=minute,
            ).replace(tzinfo=ZoneInfo(timezone_name))
            return dt.isoformat()
        except Exception:
            logger.info("Unable to parse slot '%s' in timezone %s", text, timezone_name)
            return None
