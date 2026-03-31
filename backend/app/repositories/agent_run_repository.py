from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.agent_run import AgentRun
from app.models.enums import AgentRunStatus


class AgentRunRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        conversation_id: str,
        agent_name: str,
        prompt_version: str,
        input_snapshot: dict,
        output_snapshot: dict | None,
        status: AgentRunStatus,
        latency_ms: int | None,
    ) -> AgentRun:
        agent_run = AgentRun(
            conversation_id=conversation_id,
            agent_name=agent_name,
            prompt_version=prompt_version,
            input_snapshot=input_snapshot,
            output_snapshot=output_snapshot,
            status=status,
            latency_ms=latency_ms,
        )
        self.db.add(agent_run)
        self.db.flush()
        return agent_run

    def list_by_conversation(self, conversation_id: str, *, limit: int = 25) -> list[AgentRun]:
        return (
            self.db.query(AgentRun)
            .filter(AgentRun.conversation_id == conversation_id)
            .order_by(AgentRun.created_at.desc())
            .limit(limit)
            .all()
        )
