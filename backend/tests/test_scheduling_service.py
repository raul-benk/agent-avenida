from app.models.enums import ConversationState
from app.services.scheduling_service import SchedulingService


def test_scheduling_marks_pending_slot_after_maestro_start() -> None:
    service = SchedulingService()

    updated_data, changed = service.update_post_maestro(
        current_data={
            "journey": {"e_de_joinville": True},
            "scheduling": {"status": "NOT_STARTED", "preferred_store": None, "preferred_slot": None},
        },
        maestro_payload={"command": "CMD_INICIAR_AGENDAMENTO"},
    )

    assert changed is True
    assert updated_data["scheduling"]["status"] == "PENDING_SLOT"
    assert updated_data["scheduling"]["preferred_store"] == "Joinville"


def test_scheduling_captures_slot_during_agendamento() -> None:
    service = SchedulingService()

    updated_data, changed = service.update_pre_maestro(
        current_data={"scheduling": {"status": "PENDING_SLOT", "preferred_store": "Joinville", "preferred_slot": None}},
        conversation_state=ConversationState.AGENDAMENTO,
        latest_client_message="Pode ser na quarta a tarde.",
    )

    assert changed is True
    assert updated_data["scheduling"]["status"] == "SLOT_CAPTURED_MOCK"
    assert updated_data["scheduling"]["preferred_slot"] == "Pode ser na quarta a tarde."


def test_scheduling_confirms_mock_after_close_command() -> None:
    service = SchedulingService()

    updated_data, changed = service.update_post_maestro(
        current_data={
            "scheduling": {
                "status": "SLOT_CAPTURED_MOCK",
                "preferred_store": "Joinville",
                "preferred_slot": "Quarta a tarde",
            }
        },
        maestro_payload={"command": "CMD_ENCERRAR_CONVERSA"},
    )

    assert changed is True
    assert updated_data["scheduling"]["status"] == "CONFIRMED_MOCK"
