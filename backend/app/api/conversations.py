"""Conversations router: chat history, new conversation, delete conversation."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import ChatMessage, Conversation, User
from app.db.session import get_db

router = APIRouter(prefix="/conversations", tags=["conversations"])


class CreateConversationRequest(BaseModel):
    title: Optional[str] = "New Conversation"


class ConversationSummaryOut(BaseModel):
    id: str
    title: str
    message_count: int
    created_at: str
    updated_at: str


class ChatMessageOut(BaseModel):
    id: str
    sender: str
    text: str
    citations: list = []
    trace: list = []
    grounded: bool = False
    abstained: bool = False
    faithfulness: float = 0.0
    latency_ms: float = 0.0
    intent: str = ""
    follow_up_questions: list = []
    created_at: str


class ConversationDetailOut(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    messages: List[ChatMessageOut] = []


@router.get("", response_model=List[ConversationSummaryOut])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return [
        ConversationSummaryOut(
            id=c.id,
            title=c.title,
            message_count=len(c.messages),
            created_at=str(c.created_at),
            updated_at=str(c.updated_at),
        )
        for c in convs
    ]


@router.post("", response_model=ConversationSummaryOut, status_code=201)
def create_conversation(
    req: CreateConversationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = Conversation(
        user_id=current_user.id,
        title=(req.title or "New Conversation")[:120],
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationSummaryOut(
        id=conv.id,
        title=conv.title,
        message_count=0,
        created_at=str(conv.created_at),
        updated_at=str(conv.updated_at),
    )


@router.get("/{conv_id}", response_model=ConversationDetailOut)
def get_conversation(
    conv_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conv_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(404, detail="Conversation not found")

    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return ConversationDetailOut(
        id=conv.id,
        title=conv.title,
        created_at=str(conv.created_at),
        updated_at=str(conv.updated_at),
        messages=[
            ChatMessageOut(
                id=m.id,
                sender=m.sender,
                text=m.text,
                citations=m.citations or [],
                trace=m.trace or [],
                grounded=m.grounded,
                abstained=m.abstained,
                faithfulness=m.faithfulness,
                latency_ms=m.latency_ms,
                intent=m.intent or "",
                follow_up_questions=m.follow_up_questions or [],
                created_at=str(m.created_at),
            )
            for m in msgs
        ],
    )


@router.delete("/{conv_id}", status_code=204)
def delete_conversation(
    conv_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conv_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(404, detail="Conversation not found")

    db.delete(conv)
    db.commit()
