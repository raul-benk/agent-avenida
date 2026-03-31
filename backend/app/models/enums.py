from enum import Enum


class ConversationState(str, Enum):
    ATENDIMENTO = "ATENDIMENTO"
    AGENDAMENTO = "AGENDAMENTO"
    ENCERRADA = "ENCERRADA"


class ConversationEndReason(str, Enum):
    HANDOFF_HUMAN = "HANDOFF_HUMAN"
    HANDOFF_SECTOR = "HANDOFF_SECTOR"
    FINANCING_SENT = "FINANCING_SENT"
    USER_CANCELLED = "USER_CANCELLED"
    COMPLETED = "COMPLETED"


class ConversationChannel(str, Enum):
    WEBCHAT = "WEBCHAT"
    WHATSAPP = "WHATSAPP"
    INSTAGRAM = "INSTAGRAM"


class MessageAuthor(str, Enum):
    CLIENT = "CLIENT"
    AI = "AI"
    SYSTEM = "SYSTEM"


class MessageContentType(str, Enum):
    TEXT = "TEXT"


class ProcessingCycleStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class AgentRunStatus(str, Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
