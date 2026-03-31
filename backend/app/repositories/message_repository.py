from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.message import Message
from app.models.enums import MessageAuthor, MessageContentType


class MessageRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        conversation_id: str,
        author: MessageAuthor,
        content: str,
        content_type: MessageContentType,
    ) -> Message:
        message = Message(
            conversation_id=conversation_id,
            author=author,
            content=content,
            content_type=content_type,
        )
        self.db.add(message)
        self.db.flush()
        return message

    def list_by_conversation(self, conversation_id: str) -> list[Message]:
        return (
            self.db.query(Message)
            .filter(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
            .all()
        )
