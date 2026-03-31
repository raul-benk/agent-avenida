from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.enums import ProcessingCycleStatus
from app.models.processing_cycle import ProcessingCycle


class ProcessingCycleRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, *, conversation_id: str) -> ProcessingCycle:
        cycle = ProcessingCycle(
            conversation_id=conversation_id,
            status=ProcessingCycleStatus.RUNNING,
            score_updated=False,
            list_info_updated=False,
            maestro_ran=False,
        )
        self.db.add(cycle)
        self.db.flush()
        return cycle

    def get_latest(self, conversation_id: str) -> ProcessingCycle | None:
        return (
            self.db.query(ProcessingCycle)
            .filter(ProcessingCycle.conversation_id == conversation_id)
            .order_by(ProcessingCycle.created_at.desc())
            .first()
        )

    def save(self, cycle: ProcessingCycle) -> ProcessingCycle:
        self.db.add(cycle)
        self.db.flush()
        return cycle
