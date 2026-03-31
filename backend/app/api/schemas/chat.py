from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ContactInput(BaseModel):
    name: str | None = None
    phone: str | None = None
    email: str | None = None


class ConversationPayload(BaseModel):
    id: str
    state: str
    ai_active: bool
    channel: str


class SidebarLeadPayload(BaseModel):
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    city: str | None = None
    state: str | None = None


class SidebarPhasePayload(BaseModel):
    label: str
    done: bool
    active: bool = False


class SidebarStatsPayload(BaseModel):
    message_count: int
    elapsed_label: str
    channel_label: str


class SidebarPayload(BaseModel):
    lead: SidebarLeadPayload
    status: str
    journey_stage: str
    phases: list[SidebarPhasePayload]
    interest_summary: str | None = None
    next_steps: list[str]
    stats: SidebarStatsPayload


class MessagePayload(BaseModel):
    id: str
    author: str
    content: str
    created_at: datetime


class MaestroPayload(BaseModel):
    command: str
    reason: str
    next_state: str
    missing_fields: list[str]
    response_brief: str | None = None
    confidence: float


class ProcessingPayload(BaseModel):
    id: str
    status: str
    score_updated: bool
    list_info_updated: bool
    maestro_ran: bool
    created_at: datetime
    finished_at: datetime | None = None


class SchedulingPayload(BaseModel):
    status: str
    preferred_store: str | None = None
    preferred_slot: str | None = None


class AgentCostPayload(BaseModel):
    agent_name: str
    model: str | None = None
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float


class AgentLogPayload(BaseModel):
    id: str
    agent_name: str
    status: str
    prompt_version: str | None = None
    latency_ms: int | None = None
    created_at: datetime
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    summary: str | None = None
    error: str | None = None


class DiagnosticsPayload(BaseModel):
    total_input_tokens: int
    total_output_tokens: int
    total_cost_usd: float
    costs_by_agent: list[AgentCostPayload]
    logs: list[AgentLogPayload]


class ChatSessionRequest(BaseModel):
    conversation_id: str | None = None
    contact: ContactInput = Field(default_factory=ContactInput)
    channel: str = "webchat"
    initial_vehicle_interest: str | None = None


class ChatSessionResponse(BaseModel):
    conversation: ConversationPayload
    messages: list[MessagePayload]
    sidebar: SidebarPayload
    maestro: MaestroPayload | None = None
    processing: ProcessingPayload | None = None
    scheduling: SchedulingPayload | None = None
    diagnostics: DiagnosticsPayload | None = None


class IncomingMessagePayload(BaseModel):
    author: str = "CLIENT"
    content: str
    content_type: str = "text"


class ChatMessageRequest(BaseModel):
    conversation_id: str
    message: IncomingMessagePayload


class SendMessageResponse(BaseModel):
    conversation: ConversationPayload
    appended_messages: list[MessagePayload]
    sidebar: SidebarPayload
    maestro: MaestroPayload | None = None
    processing: ProcessingPayload | None = None
    scheduling: SchedulingPayload | None = None
    diagnostics: DiagnosticsPayload | None = None


class ChatMessagesResponse(BaseModel):
    conversation_id: str
    messages: list[MessagePayload]


class ChatStateResponse(BaseModel):
    conversation: ConversationPayload
    sidebar: SidebarPayload
    maestro: MaestroPayload | None = None
    processing: ProcessingPayload | None = None
    scheduling: SchedulingPayload | None = None
    diagnostics: DiagnosticsPayload | None = None


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    detail: str
