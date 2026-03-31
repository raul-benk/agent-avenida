from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.enums import ConversationChannel, ConversationEndReason, ConversationState
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_contact_id", "contact_id"),)

    contact_id: Mapped[str] = mapped_column(ForeignKey("contacts.id"), nullable=False)
    state: Mapped[ConversationState] = mapped_column(
        Enum(ConversationState, native_enum=False),
        default=ConversationState.ATENDIMENTO,
        nullable=False,
    )
    ai_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    channel: Mapped[ConversationChannel] = mapped_column(
        Enum(ConversationChannel, native_enum=False),
        default=ConversationChannel.WEBCHAT,
        nullable=False,
    )
    end_reason: Mapped[ConversationEndReason | None] = mapped_column(
        Enum(ConversationEndReason, native_enum=False),
        nullable=True,
    )
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    contact = relationship("Contact", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation")
