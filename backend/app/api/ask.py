"""Ask router: synchronous and streaming question-answering."""

import json
import time
from datetime import datetime, timezone
from typing import AsyncIterator, List, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agent.orchestrator import run_agent
from app.api.deps import get_current_user
from app.api.metrics import record_ask
from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.logging import get_logger, get_request_id, set_request_id
from app.db.models import AuditLog, ChatMessage, Conversation, User
from app.db.session import get_db
from app.guard.semantic_cache import get_semantic_cache
from app.retrieval.embedder import get_embedder

log = get_logger(__name__)
settings = get_settings()
router = APIRouter(prefix="/ask", tags=["ask"])


class AskRequest(BaseModel):
    query: str
    top_k: Optional[int] = None
    conversation_id: Optional[str] = None


class CitationOut(BaseModel):
    chunk_id: Optional[str]
    document_id: Optional[str]
    filename: Optional[str] = None
    chunk_index: Optional[int]
    page_number: Optional[int] = 1
    text: str
    heading: str
    score: float


class TraceStepOut(BaseModel):
    step: str
    detail: str
    timestamp_ms: float


class AskResponse(BaseModel):
    answer: str
    citations: List[CitationOut]
    trace: List[TraceStepOut]
    grounded: bool
    abstained: bool
    faithfulness: float
    latency_ms: float
    token_estimate: int
    intent: str
    cached: bool = False
    conversation_id: Optional[str] = None
    follow_up_questions: List[str] = []


def _load_conversation_history(db: Session, conversation_id: Optional[str], user_id: str) -> tuple[Optional[Conversation], list]:
    if not conversation_id:
        return None, []
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == user_id)
        .first()
    )
    if not conv:
        return None, []
    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    history = [
        {"role": "user" if m.sender == "user" else "assistant", "content": m.text}
        for m in msgs[-6:]
    ]
    return conv, history


def _save_chat_turn(
    db: Session,
    conv: Optional[Conversation],
    query: str,
    answer: str,
    citations: list,
    trace: list,
    grounded: bool,
    abstained: bool,
    faithfulness: float,
    latency_ms: float,
    intent: str,
    follow_up_questions: list,
) -> None:
    if conv is None:
        return
    if conv.title == "New Conversation" and query.strip():
        conv.title = query.strip()[:80]
    conv.updated_at = datetime.now(timezone.utc)
    db.add(ChatMessage(conversation_id=conv.id, sender="user", text=query))
    db.add(
        ChatMessage(
            conversation_id=conv.id,
            sender="agent",
            text=answer,
            citations=citations,
            trace=trace,
            grounded=grounded,
            abstained=abstained,
            faithfulness=faithfulness,
            latency_ms=latency_ms,
            intent=intent,
            follow_up_questions=follow_up_questions,
        )
    )
    db.commit()


def _log_audit(
    db: Session,
    user: User,
    query: str,
    answer: str,
    chunk_ids: List[str],
    grounded: bool,
    abstained: bool,
    faithfulness: float,
    latency_ms: float,
    token_estimate: int,
) -> None:
    al = AuditLog(
        user_id=user.id,
        query=query,
        answer=answer[:2000],
        retrieved_chunk_ids=chunk_ids,
        grounded=grounded,
        abstained=abstained,
        faithfulness_score=faithfulness,
        latency_ms=latency_ms,
        token_estimate=token_estimate,
        request_id=get_request_id(),
    )
    db.add(al)
    db.commit()


@router.post("", response_model=AskResponse)
@limiter.limit(f"{settings.RATE_LIMIT_PER_MINUTE}/minute")
def ask(
    request: Request,
    req: AskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    set_request_id()
    log.info("ask_request", user=current_user.email, query=req.query[:80])

    conv, history = _load_conversation_history(db, req.conversation_id, current_user.id)

    # Semantic cache lookup (skip if conversation has prior turns so follow-ups use context)
    cache = get_semantic_cache()
    q_emb = get_embedder().embed_one(req.query)
    if not history:
        cached_entry = cache.lookup(q_emb, current_user.role, current_user.department)
        if cached_entry:
            record_ask(latency_ms=0.0, abstained=False, cached=True)
            trace_out = [{"step": "cache", "detail": "Served from semantic cache", "timestamp_ms": 0}]
            _save_chat_turn(
                db=db,
                conv=conv,
                query=req.query,
                answer=cached_entry.answer,
                citations=cached_entry.citations,
                trace=trace_out,
                grounded=True,
                abstained=False,
                faithfulness=cached_entry.faithfulness_score,
                latency_ms=0.0,
                intent="cached",
                follow_up_questions=[],
            )
            return AskResponse(
                answer=cached_entry.answer,
                citations=[CitationOut(**c) for c in cached_entry.citations],
                trace=[TraceStepOut(**t) for t in trace_out],
                grounded=True,
                abstained=False,
                faithfulness=cached_entry.faithfulness_score,
                latency_ms=0,
                token_estimate=0,
                intent="cached",
                cached=True,
                conversation_id=conv.id if conv else None,
                follow_up_questions=[],
            )

    result = run_agent(
        query=req.query,
        role=current_user.role,
        department=current_user.department,
        history=history,
    )
    record_ask(latency_ms=result.latency_ms, abstained=result.abstained, cached=False)

    # Cache the result if grounded and standalone
    if result.grounded and not result.abstained and not history:
        cache.put(
            query_embedding=q_emb,
            answer=result.answer,
            citations=result.citations,
            faithfulness_score=result.faithfulness_score,
            query=req.query,
            role=current_user.role,
            department=current_user.department,
        )

    trace_dicts = [t.__dict__ for t in result.trace]
    _save_chat_turn(
        db=db,
        conv=conv,
        query=req.query,
        answer=result.answer,
        citations=result.citations,
        trace=trace_dicts,
        grounded=result.grounded,
        abstained=result.abstained,
        faithfulness=result.faithfulness_score,
        latency_ms=result.latency_ms,
        intent=result.intent,
        follow_up_questions=result.follow_up_questions,
    )

    # Audit
    _log_audit(
        db=db,
        user=current_user,
        query=req.query,
        answer=result.answer,
        chunk_ids=[c.get("chunk_id", "") for c in result.citations],
        grounded=result.grounded,
        abstained=result.abstained,
        faithfulness=result.faithfulness_score,
        latency_ms=result.latency_ms,
        token_estimate=result.token_estimate,
    )

    return AskResponse(
        answer=result.answer,
        citations=[CitationOut(**c) for c in result.citations],
        trace=[TraceStepOut(**t) for t in trace_dicts],
        grounded=result.grounded,
        abstained=result.abstained,
        faithfulness=result.faithfulness_score,
        latency_ms=result.latency_ms,
        token_estimate=result.token_estimate,
        intent=result.intent,
        conversation_id=conv.id if conv else None,
        follow_up_questions=result.follow_up_questions,
    )


@router.post("/stream")
@limiter.limit(f"{settings.RATE_LIMIT_PER_MINUTE}/minute")
async def ask_stream(
    request: Request,
    req: AskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Server-Sent Events streaming endpoint."""

    async def event_generator() -> AsyncIterator[str]:
        from app.agent.orchestrator import (
            ABSTAIN_PHRASE,
            SYSTEM_PROMPT,
            _build_citations,
            _build_context,
            _check_coverage,
            _contextualize_query,
            _detect_intent,
            _generate_follow_ups,
        )
        from app.core.security import sanitize_query
        from app.guard.grounding import verify_grounding
        from app.llm.factory import get_llm
        from app.retrieval.retriever import retrieve

        start = time.monotonic()
        conv, history = _load_conversation_history(db, req.conversation_id, current_user.id)
        query = sanitize_query(req.query)
        search_query = _contextualize_query(query, history)
        intent = _detect_intent(query)

        yield f"data: {json.dumps({'type': 'step', 'step': 'retrieve', 'detail': f'Intent: {intent}'})}\n\n"

        chunks = retrieve(
            query=search_query,
            role=current_user.role,
            department=current_user.department,
        )
        coverage = _check_coverage(search_query, chunks)

        if not chunks or coverage < 0.34:
            elapsed = (time.monotonic() - start) * 1000
            record_ask(latency_ms=elapsed, abstained=True, cached=False)
            trace_list = [{"step": "retrieve", "detail": f"Intent: {intent} (insufficient evidence)", "timestamp_ms": elapsed}]
            _save_chat_turn(
                db=db,
                conv=conv,
                query=req.query,
                answer=ABSTAIN_PHRASE,
                citations=[],
                trace=trace_list,
                grounded=False,
                abstained=True,
                faithfulness=0.0,
                latency_ms=elapsed,
                intent=intent,
                follow_up_questions=[],
            )
            _log_audit(
                db=db,
                user=current_user,
                query=req.query,
                answer=ABSTAIN_PHRASE,
                chunk_ids=[],
                grounded=False,
                abstained=True,
                faithfulness=0.0,
                latency_ms=elapsed,
                token_estimate=0,
            )
            yield f"data: {json.dumps({'type': 'token', 'token': ABSTAIN_PHRASE})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'citations': [], 'grounded': False, 'abstained': True, 'faithfulness': 0.0, 'latency_ms': elapsed, 'intent': intent, 'follow_up_questions': [], 'conversation_id': conv.id if conv else None})}\n\n"
            return

        yield f"data: {json.dumps({'type': 'step', 'step': 'generate', 'chunks': len(chunks)})}\n\n"

        top_chunks = chunks[: settings.RERANKER_TOP_K]
        context = _build_context(top_chunks)
        messages = [{"role": "system", "content": SYSTEM_PROMPT + "\n\nContext:\n" + context}]
        for h in history[-6:]:
            if h.get("role") in ("user", "assistant") and h.get("content"):
                messages.append({"role": h["role"], "content": h["content"][:500]})
        messages.append({"role": "user", "content": query})

        llm = get_llm()
        tokens_out: List[str] = []
        try:
            for token in llm.stream(messages):
                tokens_out.append(token)
                yield f"data: {json.dumps({'type': 'token', 'token': token})}\n\n"
        except Exception as exc:
            log.warning("llm_stream_failed", error=str(exc), fallback="extractive")
            from app.llm.extractive import ExtractiveLLM

            for token in ExtractiveLLM().stream(messages):
                tokens_out.append(token)
                yield f"data: {json.dumps({'type': 'token', 'token': token})}\n\n"

        answer = "".join(tokens_out).strip()
        abstained = ABSTAIN_PHRASE.lower() in answer.lower() or len(answer) < 10
        if abstained:
            faithfulness, grounded = 0.0, False
            citations = []
            follow_ups = []
        else:
            faithfulness, grounded = verify_grounding(answer, top_chunks)
            citations = _build_citations(top_chunks)
            follow_ups = _generate_follow_ups(query, top_chunks, llm)
        elapsed = (time.monotonic() - start) * 1000
        trace_list = [
            {"step": "retrieve", "detail": f"Intent: {intent}, retrieved {len(chunks)} chunks", "timestamp_ms": elapsed * 0.4},
            {"step": "generate", "detail": f"Streamed {len(answer)} chars", "timestamp_ms": elapsed * 0.8},
            {"step": "ground", "detail": f"Faithfulness: {faithfulness:.2f}, grounded: {grounded}", "timestamp_ms": elapsed},
        ]

        record_ask(latency_ms=elapsed, abstained=abstained, cached=False)
        _save_chat_turn(
            db=db,
            conv=conv,
            query=req.query,
            answer=answer,
            citations=citations,
            trace=trace_list,
            grounded=grounded,
            abstained=abstained,
            faithfulness=faithfulness,
            latency_ms=elapsed,
            intent=intent,
            follow_up_questions=follow_ups,
        )
        _log_audit(
            db=db,
            user=current_user,
            query=req.query,
            answer=answer,
            chunk_ids=[c.get("chunk_id", "") for c in citations],
            grounded=grounded,
            abstained=abstained,
            faithfulness=faithfulness,
            latency_ms=elapsed,
            token_estimate=len(answer) // 4,
        )

        yield f"data: {json.dumps({'type': 'done', 'citations': citations, 'grounded': grounded, 'abstained': abstained, 'faithfulness': faithfulness, 'latency_ms': elapsed, 'intent': intent, 'follow_up_questions': follow_ups, 'conversation_id': conv.id if conv else None})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
