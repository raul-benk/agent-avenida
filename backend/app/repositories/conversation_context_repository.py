from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.conversation_context import ConversationContext


class ConversationContextRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, conversation_id: str) -> ConversationContext | None:
        return (
            self.db.query(ConversationContext)
            .filter(ConversationContext.conversation_id == conversation_id)
            .one_or_none()
        )

    def save(self, context: ConversationContext) -> ConversationContext:
        self.db.add(context)
        self.db.flush()
        return context
