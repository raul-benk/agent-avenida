from __future__ import annotations

from datetime import datetime, timezone

from app.models.processing_cycle import ProcessingCycle
from app.models.enums import ProcessingCycleStatus
from app.repositories.processing_cycle_repository import ProcessingCycleRepository


class ProcessingCycleService:
    def __init__(self, *, processing_cycles: ProcessingCycleRepository) -> None:
        self.processing_cycles = processing_cycles

    def start(self, *, conversation_id: str) -> ProcessingCycle:
        return self.processing_cycles.create(conversation_id=conversation_id)

    def mark_context_updated(self, cycle: ProcessingCycle) -> ProcessingCycle:
        cycle.score_updated = True
        return self.processing_cycles.save(cycle)

    def mark_list_info_updated(self, cycle: ProcessingCycle) -> ProcessingCycle:
        cycle.list_info_updated = True
        return self.processing_cycles.save(cycle)

    def mark_maestro_ran(self, cycle: ProcessingCycle) -> ProcessingCycle:
        cycle.maestro_ran = True
        return self.processing_cycles.save(cycle)

    def complete(self, cycle: ProcessingCycle) -> ProcessingCycle:
        cycle.status = ProcessingCycleStatus.COMPLETED
        cycle.finished_at = datetime.now(timezone.utc)
        return self.processing_cycles.save(cycle)

    def fail(self, cycle: ProcessingCycle) -> ProcessingCycle:
        cycle.status = ProcessingCycleStatus.FAILED
        cycle.finished_at = datetime.now(timezone.utc)
        return self.processing_cycles.save(cycle)
