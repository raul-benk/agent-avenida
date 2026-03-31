from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.mixins import UUIDPrimaryKeyMixin, utcnow


class MaestroOutput(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "maestro_outputs"
    __table_args__ = (Index("ix_maestro_outputs_conversation_id", "conversation_id"),)

    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), nullable=False)
    cycle_id: Mapped[str | None] = mapped_column(ForeignKey("processing_cycles.id"), nullable=True)
    command: Mapped[str] = mapped_column(String(100), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    raw_output: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
