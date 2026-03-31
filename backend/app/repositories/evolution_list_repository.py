from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.evolution_list import EvolutionList


class EvolutionListRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, conversation_id: str) -> EvolutionList | None:
        return (
            self.db.query(EvolutionList)
            .filter(EvolutionList.conversation_id == conversation_id)
            .one_or_none()
        )

    def save(self, evolution_list: EvolutionList) -> EvolutionList:
        self.db.add(evolution_list)
        self.db.flush()
        return evolution_list
