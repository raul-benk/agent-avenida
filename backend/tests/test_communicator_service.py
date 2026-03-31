from app.models.enums import ConversationState
from app.services.communicator_service import CommunicatorReply, CommunicatorService


class FakeConversation:
    def __init__(self, conversation_id: str, state: ConversationState) -> None:
        self.id = conversation_id
        self.state = state


class FakeLLMResult:
    def __init__(self, parsed: CommunicatorReply, model: str = "gpt-5-mini") -> None:
        self.parsed = parsed
        self.model = model
        self.response_id = "resp_456"
        self.input_tokens = 80
        self.output_tokens = 35
        self.total_tokens = 115
        self.estimated_cost_usd = 0.00009


class FakeOpenAIRunner:
    def __init__(self, parsed: CommunicatorReply) -> None:
        self.parsed = parsed
        self.last_kwargs = None

    def run_structured(self, **kwargs):
        self.last_kwargs = kwargs
        return FakeLLMResult(parsed=self.parsed)


class InMemoryAgentRunRepository:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def create(self, **kwargs):
        self.items.append(kwargs)
        return kwargs


def test_communicator_returns_llm_message_and_logs_usage() -> None:
    reply_model = CommunicatorReply(
        content="Encontrei algumas opções que combinam com o que você procura. Qual delas faz mais sentido para você?",
        message_parts=[
            "Encontrei algumas opções que combinam com o que você procura.",
            "Qual delas faz mais sentido para você?",
        ],
        tone="consultive",
        closing_conversation=False,
        offered_visit=False,
    )
    agent_runs = InMemoryAgentRunRepository()
    communicator = CommunicatorService(
        agent_runs=agent_runs,
        llm_runner=FakeOpenAIRunner(parsed=reply_model),
    )
    conversation = FakeConversation("conv-2", ConversationState.AGENDAMENTO)

    reply = communicator.compose_reply(
        conversation=conversation,
        evolution_data={"amc": {"inventory": {"matched_count": 2}}},
        maestro_payload={"command": "CMD_CONSULTAR_ESTOQUE", "missing_fields": []},
        recent_messages=[],
    )

    assert "qual delas" in reply.content.lower()
    assert agent_runs.items[-1]["output_snapshot"]["llm"]["model"] == "gpt-5-mini"


def test_communicator_can_return_closing_message() -> None:
    communicator = CommunicatorService(
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=FakeOpenAIRunner(
            parsed=CommunicatorReply(
                content="Perfeito, vou sinalizar um vendedor para continuar com você.",
                message_parts=["Perfeito, vou sinalizar um vendedor para continuar com você."],
                tone="handoff",
                closing_conversation=True,
                offered_visit=True,
            )
        ),
    )
    conversation = FakeConversation("conv-3", ConversationState.ENCERRADA)

    reply = communicator.compose_reply(
        conversation=conversation,
        evolution_data={"amc": {"visit_interest": "ACCEPTED"}},
        maestro_payload={"command": "CMD_ESCALAR_VENDEDOR", "missing_fields": []},
        recent_messages=[],
    )

    assert reply.closing_conversation is True


def test_communicator_uses_13_recent_messages_in_snapshot() -> None:
    runner = FakeOpenAIRunner(
        parsed=CommunicatorReply(
            content="Perfeito, sigo com você.",
            message_parts=["Perfeito, sigo com você."],
            tone="consultive",
            closing_conversation=False,
        )
    )
    communicator = CommunicatorService(
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-13", ConversationState.ATENDIMENTO)

    communicator.compose_reply(
        conversation=conversation,
        evolution_data={"amc": {"inventory": {"matched_count": 1}}},
        maestro_payload={"command": "CMD_CONTINUAR_CONVERSA", "missing_fields": []},
        recent_messages=[
            {"author": "CLIENT", "content": f"msg {index}", "created_at": "2026-03-30T12:00:00Z"}
            for index in range(20)
        ],
    )

    payload = runner.last_kwargs["user_payload"]
    assert len(payload["recent_messages"]) == 13
    assert payload["recent_messages"][0]["content"] == "msg 0"
    assert payload["recent_messages"][-1]["content"] == "msg 12"


def test_communicator_includes_full_history_in_snapshot() -> None:
    runner = FakeOpenAIRunner(
        parsed=CommunicatorReply(
            content="Qual forma de pagamento voce prefere?",
            message_parts=["Qual forma de pagamento voce prefere?"],
            tone="consultive",
            closing_conversation=False,
        )
    )
    communicator = CommunicatorService(
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-full", ConversationState.ATENDIMENTO)

    communicator.compose_reply(
        conversation=conversation,
        evolution_data={"amc": {"negotiation_method": None}},
        maestro_payload={"command": "CMD_CONTINUAR_CONVERSA", "missing_fields": []},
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


def test_communicator_full_history_keeps_complete_message_content() -> None:
    runner = FakeOpenAIRunner(
        parsed=CommunicatorReply(
            content="Sigo por aqui.",
            message_parts=["Sigo por aqui."],
            tone="consultive",
            closing_conversation=False,
        )
    )
    communicator = CommunicatorService(
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-full-content", ConversationState.ATENDIMENTO)
    long_message = "y" * 300

    communicator.compose_reply(
        conversation=conversation,
        evolution_data={"amc": {"negotiation_method": None}},
        maestro_payload={"command": "CMD_CONTINUAR_CONVERSA", "missing_fields": []},
        recent_messages=[],
        full_messages=[
            {"author": "CLIENT", "content": long_message, "created_at": "2026-03-30T12:00:00Z"},
        ],
    )

    payload = runner.last_kwargs["user_payload"]
    assert payload["full_messages"][0]["content"] == long_message


def test_communicator_blocks_photo_and_internal_code_mentions_in_inventory_flow() -> None:
    runner = FakeOpenAIRunner(
        parsed=CommunicatorReply(
            content="Achei o modelo exato, codigo AMP7947. Quer que eu te envie fotos e detalhes?",
            message_parts=["Achei o modelo exato, codigo AMP7947. Quer que eu te envie fotos e detalhes?"],
            tone="consultive",
            closing_conversation=False,
        )
    )
    communicator = CommunicatorService(
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-guard", ConversationState.ATENDIMENTO)

    reply = communicator.compose_reply(
        conversation=conversation,
        evolution_data={"amc": {"inventory": {"matched_count": 2}}},
        maestro_payload={"command": "CMD_CONSULTAR_ESTOQUE", "missing_fields": []},
        recent_messages=[],
    )

    lowered = reply.content.lower()
    assert "foto" not in lowered
    assert "detalhe" not in lowered
    assert "amp7947" not in lowered
    assert "qual modelo" in lowered or "qual opcao" in lowered


def test_communicator_rewrites_inventory_message_when_vehicle_has_no_updated_price() -> None:
    runner = FakeOpenAIRunner(
        parsed=CommunicatorReply(
            content="Temos o Gol City e o valor exato eu confirmo aqui. Quer que eu te envie mais detalhes?",
            message_parts=["Temos o Gol City e o valor exato eu confirmo aqui. Quer que eu te envie mais detalhes?"],
            tone="consultive",
            closing_conversation=False,
        )
    )
    communicator = CommunicatorService(
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-no-price", ConversationState.ATENDIMENTO)

    reply = communicator.compose_reply(
        conversation=conversation,
        evolution_data={
            "amc": {
                "inventory": {
                    "matched_count": 1,
                    "matched_vehicles": [
                        {
                            "title": "Volkswagen Gol City",
                            "version": "Gol City (Trend)/Titan 1.0 T. Flex",
                            "year": "05/05",
                            "color": "Vermelha",
                            "km": 200243,
                            "price_brl": None,
                        }
                    ],
                }
            }
        },
        maestro_payload={"command": "CMD_CONSULTAR_ESTOQUE", "missing_fields": []},
        recent_messages=[],
    )

    lowered = reply.content.lower()
    assert "sem preco atualizado" in lowered
    assert "gol city" in lowered
    assert "ano 05/05" in lowered
    assert "cor vermelha" in lowered
    assert "200.243 km" in lowered
    assert "confirmo" not in lowered
    assert "quer seguir com esse modelo" in lowered


def test_communicator_rewrites_multiple_inventory_options_with_available_data() -> None:
    runner = FakeOpenAIRunner(
        parsed=CommunicatorReply(
            content="Quer que eu te envie fotos dessas opcoes?",
            message_parts=["Quer que eu te envie fotos dessas opcoes?"],
            tone="consultive",
            closing_conversation=False,
        )
    )
    communicator = CommunicatorService(
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-multi-no-price", ConversationState.ATENDIMENTO)

    reply = communicator.compose_reply(
        conversation=conversation,
        evolution_data={
            "amc": {
                "inventory": {
                    "matched_count": 2,
                    "matched_vehicles": [
                        {
                            "title": "Ford KA SE",
                            "version": "KA SE 1.5 SD",
                            "year": "15/16",
                            "color": "Branca",
                            "km": 122700,
                            "price_brl": 43900.0,
                        },
                        {
                            "title": "Ford KA SE",
                            "version": "KA SE 1.0 HA C",
                            "year": "19/20",
                            "color": "Branca",
                            "km": 96165,
                            "price_brl": None,
                        },
                    ],
                }
            }
        },
        maestro_payload={"command": "CMD_CONSULTAR_ESTOQUE", "missing_fields": []},
        recent_messages=[],
    )

    lowered = reply.content.lower()
    assert "ford ka se" in lowered
    assert "ano 15/16" in lowered
    assert "122.700 km" in lowered
    assert "r$ 43.900,00" in lowered
    assert "ano 19/20" in lowered
    assert "96.165 km" in lowered
    assert "sem preco atualizado" in lowered
    assert "qual modelo voce quer seguir" in lowered


def test_communicator_handoff_does_not_ask_name_or_question() -> None:
    runner = FakeOpenAIRunner(
        parsed=CommunicatorReply(
            content="Perfeito, vou preparar agora. Me passa seu nome completo para incluir na proposta?",
            message_parts=["Perfeito, vou preparar agora. Me passa seu nome completo para incluir na proposta?"],
            tone="consultive",
            closing_conversation=False,
            asked_name=True,
        )
    )
    communicator = CommunicatorService(
        agent_runs=InMemoryAgentRunRepository(),
        llm_runner=runner,
    )
    conversation = FakeConversation("conv-handoff-guard", ConversationState.ATENDIMENTO)

    reply = communicator.compose_reply(
        conversation=conversation,
        evolution_data={"amc": {"ready_for_handoff": True, "handoff_reason": "TRADE_QUALIFIED"}},
        maestro_payload={"command": "CMD_ESCALAR_VENDEDOR", "missing_fields": []},
        recent_messages=[],
    )

    lowered = reply.content.lower()
    assert "nome" not in lowered
    assert "?" not in lowered
    assert "especialista" in lowered
