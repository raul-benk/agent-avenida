from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.enums import ProcessingCycleStatus
from app.models.mixins import UUIDPrimaryKeyMixin, utcnow


class ProcessingCycle(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "processing_cycles"
    __table_args__ = (Index("ix_processing_cycles_conversation_id", "conversation_id"),)

    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), nullable=False)
    status: Mapped[ProcessingCycleStatus] = mapped_column(
        Enum(ProcessingCycleStatus, native_enum=False),
        default=ProcessingCycleStatus.PENDING,
        nullable=False,
    )
    score_updated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    list_info_updated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    maestro_ran: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
