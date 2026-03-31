from app.models.enums import MessageAuthor
from app.services.data_collector_service import DataCollectorService


def test_build_initial_state_includes_amc_defaults() -> None:
    service = DataCollectorService()

    data, active_chunks = service.build_initial_state()

    assert data["schema_version"] == "1.0.0"
    assert active_chunks == ["00_cliente_base"]


def test_update_from_messages_extracts_vehicle_negotiation_and_inventory() -> None:
    service = DataCollectorService()
    current_data, current_active_chunks = service.build_initial_state()

    updated_data, active_chunks = service.update_from_messages(
        current_data=current_data,
        current_active_chunks=current_active_chunks,
        messages=[
            {"author": "CLIENT", "content": "Me chamo Raul."},
            {"author": "CLIENT", "content": "Quero um Ford Ka até 50 mil e pretendo financiar."},
        ],
    )

    assert "amc_context" in active_chunks
    assert updated_data["lead"]["profile"]["name"] == "Raul"
    assert updated_data["amc"]["negotiation_method"] == "Financiamento"
    assert updated_data["amc"]["vehicle_query"]["model_query"] is not None
    assert updated_data["amc"]["inventory"]["matched_count"] >= 1
    assert updated_data["lead"]["vehicle_interest"]["summary"] is not None


def test_update_from_messages_marks_visit_declined_and_handoff_ready() -> None:
    service = DataCollectorService()
    current_data, current_active_chunks = service.build_initial_state()

    updated_data, _ = service.update_from_messages(
        current_data=current_data,
        current_active_chunks=current_active_chunks,
        messages=[
            {"author": "CLIENT", "content": "Quero um HB20."},
            {"author": "CLIENT", "content": "Vou pagar à vista."},
            {"author": "CLIENT", "content": "Não quero visitar a loja agora."},
        ],
    )

    assert updated_data["amc"]["visit_interest"] == "DECLINED"
    assert updated_data["amc"]["ready_for_handoff"] is True
    assert updated_data["amc"]["handoff_reason"] == "VISIT_DECLINED"


def test_update_from_messages_accepts_enum_authors() -> None:
    service = DataCollectorService()
    current_data, current_active_chunks = service.build_initial_state()

    class RuntimeMessage:
        def __init__(self, author: MessageAuthor, content: str) -> None:
            self.author = author
            self.content = content

    updated_data, _ = service.update_from_messages(
        current_data=current_data,
        current_active_chunks=current_active_chunks,
        messages=[
            RuntimeMessage(MessageAuthor.CLIENT, "Quero alguma SUV."),
            RuntimeMessage(MessageAuthor.CLIENT, "Pode ser no financiamento."),
        ],
    )

    assert updated_data["amc"]["vehicle_query"]["category_query"] == "SUV"
    assert updated_data["amc"]["negotiation_method"] == "Financiamento"


def test_update_from_messages_extracts_trade_details_without_reasking_known_fields() -> None:
    service = DataCollectorService()
    current_data, current_active_chunks = service.build_initial_state()

    updated_data, _ = service.update_from_messages(
        current_data=current_data,
        current_active_chunks=current_active_chunks,
        messages=[
            {"author": "CLIENT", "content": "Tenho um Corsa 2000."},
            {"author": "CLIENT", "content": "Tá com 350 mil km."},
        ],
    )

    trade = updated_data["qualification"]["trade"]

    assert updated_data["amc"]["negotiation_method"] == "Troca"
    assert trade["detected"] is True
    assert trade["current_vehicle_model"] == "Corsa"
    assert trade["current_vehicle_year"] == 2000
    assert trade["current_vehicle_km"] == 350000
    assert trade["missing_fields"] == []
    assert updated_data["amc"]["ready_for_handoff"] is True
    assert updated_data["amc"]["handoff_reason"] == "TRADE_QUALIFIED"


def test_update_from_messages_does_not_mark_trade_from_isolated_year_reference() -> None:
    service = DataCollectorService()
    current_data, current_active_chunks = service.build_initial_state()

    updated_data, _ = service.update_from_messages(
        current_data=current_data,
        current_active_chunks=current_active_chunks,
        messages=[
            {"author": "CLIENT", "content": "Estou buscando um Ford KA."},
            {"author": "CLIENT", "content": "Gostei desse 2015."},
        ],
    )

    trade = updated_data["qualification"]["trade"]

    assert trade["detected"] is False
    assert trade["current_vehicle_model"] is None
    assert trade["current_vehicle_year"] is None
    assert trade["missing_fields"] == []
    assert updated_data["amc"]["negotiation_method"] is None
