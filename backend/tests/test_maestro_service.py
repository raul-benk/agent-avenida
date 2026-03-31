from app.models.enums import ConversationState
from app.repositories.agent_run_repository import AgentRunRepository
from app.repositories.maestro_output_repository import MaestroOutputRepository
from app.services.maestro_service import MaestroDecision, MaestroService


class FakeConversation:
    def __init__(self, conversation_id: str, state: ConversationState) -> None:
        self.id = conversation_id
        self.state = state


class FakeLLMResult:
    def __init__(self, parsed: MaestroDecision, model: str = "gpt-5-mini") -> None:
        self.parsed = parsed
        self.model = model
        self.response_id = "resp_123"
        self.input_tokens = 120
        self.output_tokens = 40
        self.total_tokens = 160
        self.estimated_cost_usd = 0.00011


class FakeOpenAIRunner:
    def __init__(self, parsed: MaestroDecision) -> None:
        self.parsed = parsed
        self.last_kwargs = None

    def run_structured(self, **kwargs):
        self.last_kwargs = kwargs
        return FakeLLMResult(parsed=self.parsed)


class InMemoryMaestroOutputRepository:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def create(self, **kwargs):
        self.items.append(kwargs)
        return kwargs

    def get_latest(self, conversation_id: str):
        for item in reversed(self.items):
            if item["conversation_id"] == conversation_id:
                class Result:
                    def __init__(self, payload_json: dict) -> None:
                        self.payload_json = payload_json
                return Result(item["payload_json"])
        return None


class InMemoryAgentRunRepository:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def create(self, **kwargs):
        self.items.append(kwargs)
        return kwargs


def test_maestro_persists_llm_decision_and_updates_state() -> None:
    decision = MaestroDecision(
        command="CMD_CONSULTAR_ESTOQUE",
        reason="Há opções de estoque aderentes ao que o lead procura.",
        next_state="ATENDIMENTO",
        missing_fields=["amc.negotiation_method"],
        response_brief="Apresentar opções e pedir o método de negociação.",
        confidence=0.93,
    )
    agent_runs = InMemoryAgentRunRepository()
    maestro_outputs = InMemoryMaestroOutputRepository()
    maestro = MaestroService(
        maestro_outputs=maestro_outputs,
        agent_runs=agent_runs,
        llm_runner=FakeOpenAIRunner(parsed=decision),
    )
    conversation = FakeConversation("conv-2", ConversationState.ATENDIMENTO)

    result = maestro.decide(
        conversation=conversation,
        evolution_data={
            "qualification": {"negotiation_method": None},
            "amc": {
                "vehicle_query": {"raw_query": "Ford Ka", "model_query": "Ford Ka"},
                "inventory": {"matched_count": 2},
            },
        },
        recent_messages=[{"author": "CLIENT", "content": "Quero um Ford Ka."}],
        cycle_id="cycle-1",
    )

    assert result.command == "CMD_CONSULTAR_ESTOQUE"
    assert conversation.state == ConversationState.ATENDIMENTO
    assert maestro_outputs.items[-1]["cycle_id"] == "cycle-1"
    assert agent_runs.items[-1]["output_snapshot"]["llm"]["model"] == "gpt-5-mini"


def test_maestro_exposes_latest_payload() -> None:
    decision = MaestroDecision(
        command="CMD_CONTINUAR_CONVERSA",
        reason="Ainda falta o método de negociação.",
        next_state="ATENDIMENTO",
        missing_fields=["amc.negotiation_method"],
        response_brief="Perguntar como o lead pretende comprar.",
        confidence=0.9,
    )
    maestro = MaestroService(
        maestro_outputs=InMemoryMaestroOutputRepository(),
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=FakeOpenAIRunner(parsed=decision),
    )
    conversation = FakeConversation("conv-1", ConversationState.ATENDIMENTO)

    maestro.decide(
        conversation=conversation,
        evolution_data={"amc": {"vehicle_query": {"raw_query": "SUV"}}},
        recent_messages=[],
    )

    latest_payload = maestro.get_latest_payload("conv-1")
    assert latest_payload is not None
    assert latest_payload["missing_fields"] == ["amc.negotiation_method"]


def test_maestro_uses_13_recent_messages_in_snapshot() -> None:
    decision = MaestroDecision(
        command="CMD_CONTINUAR_CONVERSA",
        reason="Continuar coleta.",
        next_state="ATENDIMENTO",
        missing_fields=[],
        response_brief="Faça uma pergunta objetiva.",
        confidence=0.9,
    )
    runner = FakeOpenAIRunner(parsed=decision)
    maestro = MaestroService(
        maestro_outputs=InMemoryMaestroOutputRepository(),
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-13", ConversationState.ATENDIMENTO)

    maestro.decide(
        conversation=conversation,
        evolution_data={"amc": {"vehicle_query": {"raw_query": "SUV"}}},
        recent_messages=[
            {"author": "CLIENT", "content": f"msg {index}", "created_at": "2026-03-30T12:00:00Z"}
            for index in range(20)
        ],
    )

    payload = runner.last_kwargs["user_payload"]
    assert len(payload["recent_messages"]) == 13
    assert payload["recent_messages"][0]["content"] == "msg 0"
    assert payload["recent_messages"][-1]["content"] == "msg 12"


def test_maestro_includes_full_history_in_snapshot() -> None:
    decision = MaestroDecision(
        command="CMD_CONTINUAR_CONVERSA",
        reason="Continuar coleta.",
        next_state="ATENDIMENTO",
        missing_fields=[],
        response_brief="Pergunte o metodo de negociacao.",
        confidence=0.9,
    )
    runner = FakeOpenAIRunner(parsed=decision)
    maestro = MaestroService(
        maestro_outputs=InMemoryMaestroOutputRepository(),
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-full", ConversationState.ATENDIMENTO)

    maestro.decide(
        conversation=conversation,
        evolution_data={"amc": {"vehicle_query": {"raw_query": "Ford KA"}}},
        recent_messages=[
            {"author": "CLIENT", "content": "msg recente", "created_at": "2026-03-30T12:00:00Z"},
        ],
        full_messages=[
            {"author": "CLIENT", "content": f"msg {index}", "created_at": "2026-03-30T12:00:00Z"}
            for index in range(30)
        ],
    )

    payload = runner.last_kwargs["user_payload"]
    assert len(payload["recent_messages"]) == 1
    assert len(payload["full_messages"]) == 30
    assert payload["full_messages"][0]["content"] == "msg 0"
    assert payload["full_messages"][-1]["content"] == "msg 29"


def test_maestro_full_history_keeps_complete_message_content() -> None:
    decision = MaestroDecision(
        command="CMD_CONTINUAR_CONVERSA",
        reason="Continuar coleta.",
        next_state="ATENDIMENTO",
        missing_fields=[],
        response_brief="Pergunte o metodo de negociacao.",
        confidence=0.9,
    )
    runner = FakeOpenAIRunner(parsed=decision)
    maestro = MaestroService(
        maestro_outputs=InMemoryMaestroOutputRepository(),
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-full-content", ConversationState.ATENDIMENTO)
    long_message = "x" * 300

    maestro.decide(
        conversation=conversation,
        evolution_data={"amc": {"vehicle_query": {"raw_query": "Ford KA"}}},
        recent_messages=[],
        full_messages=[
            {"author": "CLIENT", "content": long_message, "created_at": "2026-03-30T12:00:00Z"},
        ],
    )

    payload = runner.last_kwargs["user_payload"]
    assert payload["full_messages"][0]["content"] == long_message


def test_maestro_forces_inventory_consult_before_negotiation_when_exact_match_exists() -> None:
    decision = MaestroDecision(
        command="CMD_CONTINUAR_CONVERSA",
        reason="Perguntar negociação.",
        next_state="ATENDIMENTO",
        missing_fields=["qualification.negotiation_method"],
        response_brief="Pergunte negociação.",
        confidence=0.95,
    )
    runner = FakeOpenAIRunner(parsed=decision)
    maestro = MaestroService(
        maestro_outputs=InMemoryMaestroOutputRepository(),
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-guard-1", ConversationState.ATENDIMENTO)

    result = maestro.decide(
        conversation=conversation,
        evolution_data={
            "amc": {
                "vehicle_query": {"raw_query": "Gol"},
                "inventory_query_handled": None,
                "inventory": {"exact_match_found": True, "matched_count": 1, "matched_vehicles": [{"id": "1"}]},
            }
        },
        recent_messages=[],
    )

    assert result.command == "CMD_CONSULTAR_ESTOQUE"
    assert "inventory-first" in result.reason.lower()


def test_maestro_forces_alternatives_when_exact_match_not_found_but_similar_exists() -> None:
    decision = MaestroDecision(
        command="CMD_CONTINUAR_CONVERSA",
        reason="Perguntar negociação.",
        next_state="ATENDIMENTO",
        missing_fields=["qualification.negotiation_method"],
        response_brief="Pergunte negociação.",
        confidence=0.95,
    )
    runner = FakeOpenAIRunner(parsed=decision)
    maestro = MaestroService(
        maestro_outputs=InMemoryMaestroOutputRepository(),
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-guard-2", ConversationState.ATENDIMENTO)

    result = maestro.decide(
        conversation=conversation,
        evolution_data={
            "amc": {
                "vehicle_query": {"raw_query": "Gol"},
                "inventory_query_handled": None,
                "inventory": {"exact_match_found": False, "matched_count": 2, "matched_vehicles": [{"id": "1"}, {"id": "2"}]},
            }
        },
        recent_messages=[],
    )

    assert result.command == "CMD_SUGERIR_ALTERNATIVAS"
    assert "inventory-first" in result.reason.lower()


def test_maestro_forces_seller_handoff_when_trade_is_fully_qualified() -> None:
    decision = MaestroDecision(
        command="CMD_CONTINUAR_CONVERSA",
        reason="Coletar mais dados.",
        next_state="ATENDIMENTO",
        missing_fields=["lead.profile.name"],
        response_brief="Pergunte o nome.",
        confidence=0.95,
    )
    runner = FakeOpenAIRunner(parsed=decision)
    maestro = MaestroService(
        maestro_outputs=InMemoryMaestroOutputRepository(),
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-trade-handoff", ConversationState.ATENDIMENTO)

    result = maestro.decide(
        conversation=conversation,
        evolution_data={
            "amc": {
                "ready_for_handoff": True,
                "handoff_reason": "TRADE_QUALIFIED",
                "vehicle_query": {"raw_query": "Ford KA SE"},
                "inventory_query_handled": "Ford KA SE",
            },
            "qualification": {
                "negotiation_method": "Troca",
                "trade": {
                    "detected": True,
                    "missing_fields": [],
                    "current_vehicle_model": "Corsa",
                    "current_vehicle_year": 2007,
                    "current_vehicle_km": 230000,
                },
            },
        },
        recent_messages=[],
    )

    assert result.command == "CMD_ESCALAR_VENDEDOR"
    assert "trade-qualified" in result.reason.lower()
    assert "sem perguntar nome" in (result.response_brief or "").lower()
