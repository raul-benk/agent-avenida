from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.maestro_output import MaestroOutput


class MaestroOutputRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        conversation_id: str,
        cycle_id: str | None,
        command: str,
        payload_json: dict,
        raw_output: str,
    ) -> MaestroOutput:
        output = MaestroOutput(
            conversation_id=conversation_id,
            cycle_id=cycle_id,
            command=command,
            payload_json=payload_json,
            raw_output=raw_output,
        )
        self.db.add(output)
        self.db.flush()
        return output

    def get_latest(self, conversation_id: str) -> MaestroOutput | None:
        return (
            self.db.query(MaestroOutput)
            .filter(MaestroOutput.conversation_id == conversation_id)
            .order_by(MaestroOutput.created_at.desc())
            .first()
        )
