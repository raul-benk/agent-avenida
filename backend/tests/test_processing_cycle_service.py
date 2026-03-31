from dataclasses import dataclass

from app.models.enums import ProcessingCycleStatus
from app.services.processing_cycle_service import ProcessingCycleService


@dataclass
class FakeCycle:
    id: str
    conversation_id: str
    status: ProcessingCycleStatus
    score_updated: bool
    list_info_updated: bool
    maestro_ran: bool
    created_at: object | None = None
    finished_at: object | None = None


class InMemoryProcessingCycleRepository:
    def __init__(self) -> None:
        self.items: list[FakeCycle] = []

    def create(self, *, conversation_id: str) -> FakeCycle:
        cycle = FakeCycle(
            id=f"cycle-{len(self.items) + 1}",
            conversation_id=conversation_id,
            status=ProcessingCycleStatus.RUNNING,
            score_updated=False,
            list_info_updated=False,
            maestro_ran=False,
        )
        self.items.append(cycle)
        return cycle

    def save(self, cycle: FakeCycle) -> FakeCycle:
        return cycle


def test_processing_cycle_marks_pipeline_completion() -> None:
    service = ProcessingCycleService(processing_cycles=InMemoryProcessingCycleRepository())

    cycle = service.start(conversation_id="conv-1")
    cycle = service.mark_context_updated(cycle)
    cycle = service.mark_list_info_updated(cycle)
    cycle = service.mark_maestro_ran(cycle)
    cycle = service.complete(cycle)

    assert cycle.status == ProcessingCycleStatus.COMPLETED
    assert cycle.score_updated is True
    assert cycle.list_info_updated is True
    assert cycle.maestro_ran is True
    assert cycle.finished_at is not None
