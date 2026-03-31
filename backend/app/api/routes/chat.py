from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.schemas.chat import (
    ChatMessageRequest,
    ChatMessagesResponse,
    ChatSessionRequest,
    ChatSessionResponse,
    ChatStateResponse,
    SendMessageResponse,
)
from app.core.db import get_db
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/session", response_model=ChatSessionResponse, status_code=status.HTTP_200_OK)
def create_or_resume_session(payload: ChatSessionRequest, db: Session = Depends(get_db)) -> ChatSessionResponse:
    service = ChatService(db)
    return service.create_or_resume_session(payload)


@router.post("/messages", response_model=SendMessageResponse, status_code=status.HTTP_200_OK)
def send_message(payload: ChatMessageRequest, db: Session = Depends(get_db)) -> SendMessageResponse:
    service = ChatService(db)
    return service.send_message(payload)


@router.get("/{conversation_id}/messages", response_model=ChatMessagesResponse, status_code=status.HTTP_200_OK)
def list_messages(conversation_id: str, db: Session = Depends(get_db)) -> ChatMessagesResponse:
    service = ChatService(db)
    return service.list_messages(conversation_id)


@router.get("/{conversation_id}/state", response_model=ChatStateResponse, status_code=status.HTTP_200_OK)
def get_state(conversation_id: str, db: Session = Depends(get_db)) -> ChatStateResponse:
    service = ChatService(db)
    return service.get_state(conversation_id)
