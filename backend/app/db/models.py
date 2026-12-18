"""SQLAlchemy models for all persistent entities."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, relationship


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: str = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    email: str = Column(String, unique=True, index=True, nullable=False)
    hashed_password: str = Column(String, nullable=False)
    role: str = Column(String, default="employee")  # employee | manager | admin
    department: str = Column(String, default="general")
    is_active: bool = Column(Boolean, default=True)
    created_at: datetime = Column(DateTime(timezone=True), default=_now)

    queries = relationship("AuditLog", back_populates="user", lazy="dynamic")
    feedback = relationship("Feedback", back_populates="user", lazy="dynamic")


class Document(Base):
    __tablename__ = "documents"

    id: str = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    filename: str = Column(String, nullable=False)
    title: str = Column(String, default="")
    department: str = Column(String, default="general")
    confidentiality: str = Column(String, default="public")  # public | internal | confidential | restricted
    file_type: str = Column(String)
    file_size: int = Column(Integer, default=0)
    chunk_count: int = Column(Integer, default=0)
    pii_types_redacted: JSON = Column(JSON, default=list)
    metadata_: JSON = Column(JSON, default=dict)
    summary: str = Column(Text, default="")
    entities: JSON = Column(JSON, default=list)  # for knowledge graph
    is_superseded: bool = Column(Boolean, default=False)
    superseded_by: str = Column(String, nullable=True)
    processing_status: str = Column(String, default="completed")  # pending | processing | completed | failed
    storage_path: str = Column(String, default="")
    content_hash: str = Column(String, index=True, default="")
    error_message: str = Column(Text, default="")
    uploaded_by: str = Column(String, ForeignKey("users.id"), nullable=True)
    created_at: datetime = Column(DateTime(timezone=True), default=_now)
    indexed_at: datetime = Column(DateTime(timezone=True), nullable=True)

    chunks = relationship("ChunkRecord", back_populates="document", lazy="dynamic")


class ChunkRecord(Base):
    __tablename__ = "chunks"

    id: str = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id: str = Column(String, ForeignKey("documents.id"), nullable=False)
    chunk_index: int = Column(Integer, default=0)
    page_number: int = Column(Integer, default=1)
    text: str = Column(Text, nullable=False)
    heading_context: str = Column(String, default="")
    department: str = Column(String, default="general")
    confidentiality: str = Column(String, default="public")
    has_pii: bool = Column(Boolean, default=False)
    created_at: datetime = Column(DateTime(timezone=True), default=_now)

    document = relationship("Document", back_populates="chunks")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: str = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: str = Column(String, ForeignKey("users.id"), nullable=True)
    query: str = Column(Text)
    answer: str = Column(Text, default="")
    retrieved_chunk_ids: JSON = Column(JSON, default=list)
    grounded: bool = Column(Boolean, default=False)
    abstained: bool = Column(Boolean, default=False)
    faithfulness_score: float = Column(Float, default=0.0)
    latency_ms: float = Column(Float, default=0.0)
    token_estimate: int = Column(Integer, default=0)
    request_id: str = Column(String, default="")
    created_at: datetime = Column(DateTime(timezone=True), default=_now)

    user = relationship("User", back_populates="queries")


class Feedback(Base):
    __tablename__ = "feedback"

    id: str = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: str = Column(String, ForeignKey("users.id"), nullable=True)
    query: str = Column(Text)
    answer: str = Column(Text, default="")
    rating: int = Column(Integer)  # 1 (thumbs up) or -1 (thumbs down)
    comment: str = Column(Text, default="")
    created_at: datetime = Column(DateTime(timezone=True), default=_now)

    user = relationship("User", back_populates="feedback")


class Conversation(Base):
    __tablename__ = "conversations"

    id: str = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: str = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    title: str = Column(String, default="New Conversation")
    created_at: datetime = Column(DateTime(timezone=True), default=_now)
    updated_at: datetime = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    messages = relationship(
        "ChatMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: str = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    conversation_id: str = Column(String, ForeignKey("conversations.id"), nullable=False, index=True)
    sender: str = Column(String, nullable=False)  # "user" | "agent"
    text: str = Column(Text, default="")
    citations: JSON = Column(JSON, default=list)
    trace: JSON = Column(JSON, default=list)
    grounded: bool = Column(Boolean, default=False)
    abstained: bool = Column(Boolean, default=False)
    faithfulness: float = Column(Float, default=0.0)
    latency_ms: float = Column(Float, default=0.0)
    intent: str = Column(String, default="")
    follow_up_questions: JSON = Column(JSON, default=list)
    created_at: datetime = Column(DateTime(timezone=True), default=_now)

    conversation = relationship("Conversation", back_populates="messages")


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: str = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    run_label: str = Column(String, default="")
    dataset_size: int = Column(Integer, default=0)
    llm_provider: str = Column(String, default="")
    embed_model: str = Column(String, default="")
    ablation_json: JSON = Column(JSON, default=dict)
    rag_metrics_json: JSON = Column(JSON, default=dict)
    security_json: JSON = Column(JSON, default=dict)
    per_question_json: JSON = Column(JSON, default=list)
    markdown_report: str = Column(Text, default="")
    duration_seconds: float = Column(Float, default=0.0)
    created_at: datetime = Column(DateTime(timezone=True), default=_now)
