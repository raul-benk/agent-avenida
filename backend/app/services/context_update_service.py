from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime


class ContextUpdateService:
    WINDOW_SIZE = 13

    @classmethod
    def append_message(
        cls,
        *,
        current_snapshot: Mapping[str, object] | None,
        author: str,
        content: str,
        created_at: datetime,
        current_message_count: int,
    ) -> tuple[dict[str, object], int]:
        snapshot_messages = cls._extract_messages(current_snapshot)
        new_entry = {
            "author": author,
            "content": content,
            "created_at": created_at.isoformat(),
        }
        updated_messages = [new_entry, *snapshot_messages][: cls.WINDOW_SIZE]
        updated_snapshot: dict[str, object] = {
            "messages": updated_messages,
            "window_size": cls.WINDOW_SIZE,
        }
        return updated_snapshot, current_message_count + 1

    @classmethod
    def _extract_messages(cls, snapshot: Mapping[str, object] | None) -> list[dict[str, object]]:
        if not snapshot:
            return []

        messages = snapshot.get("messages")
        if not isinstance(messages, list):
            return []

        extracted: list[dict[str, object]] = []
        for item in messages:
            if isinstance(item, dict):
                extracted.append(item)
        return extracted[: cls.WINDOW_SIZE]
