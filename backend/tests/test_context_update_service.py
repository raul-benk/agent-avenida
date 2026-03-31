from datetime import datetime, timezone

from app.services.context_update_service import ContextUpdateService


def test_append_message_keeps_most_recent_at_position_zero() -> None:
    created_at = datetime(2026, 3, 27, 18, 0, tzinfo=timezone.utc)

    snapshot, message_count = ContextUpdateService.append_message(
        current_snapshot={"messages": [], "window_size": 13},
        author="CLIENT",
        content="Primeira mensagem",
        created_at=created_at,
        current_message_count=0,
    )

    assert message_count == 1
    assert snapshot["window_size"] == 13
    messages = snapshot["messages"]
    assert isinstance(messages, list)
    assert messages[0]["author"] == "CLIENT"
    assert messages[0]["content"] == "Primeira mensagem"
    assert messages[0]["created_at"] == created_at.isoformat()


def test_append_message_discards_entries_beyond_window_limit() -> None:
    snapshot: dict[str, object] = {"messages": [], "window_size": 13}
    message_count = 0

    for index in range(15):
        created_at = datetime(2026, 3, 27, 18, index, tzinfo=timezone.utc)
        snapshot, message_count = ContextUpdateService.append_message(
            current_snapshot=snapshot,
            author="CLIENT" if index % 2 == 0 else "AI",
            content=f"mensagem-{index}",
            created_at=created_at,
            current_message_count=message_count,
        )

    messages = snapshot["messages"]
    assert isinstance(messages, list)
    assert len(messages) == 13
    assert message_count == 15
    assert messages[0]["content"] == "mensagem-14"
    assert messages[-1]["content"] == "mensagem-2"
