from __future__ import annotations

from sqlalchemy.orm import Session, joinedload

from app.models.conversation import Conversation
from app.models.enums import ConversationChannel, ConversationState


class ConversationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, conversation_id: str) -> Conversation | None:
        return (
            self.db.query(Conversation)
            .options(joinedload(Conversation.contact))
            .filter(Conversation.id == conversation_id)
            .one_or_none()
        )

    def create(self, *, contact_id: str, channel: ConversationChannel) -> Conversation:
        conversation = Conversation(
            contact_id=contact_id,
            channel=channel,
            state=ConversationState.ATENDIMENTO,
            ai_active=True,
        )
        self.db.add(conversation)
        self.db.flush()
        return conversation
