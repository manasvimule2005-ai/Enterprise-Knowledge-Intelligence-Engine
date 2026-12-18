"""Admin router: audit log, knowledge gaps, contradictions."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.db.models import AuditLog, User
from app.db.session import get_db

router = APIRouter(prefix="/admin", tags=["admin"])


class AuditEntry(BaseModel):
    id: str
    user_id: str | None
    query: str
    answer: str
    grounded: bool
    abstained: bool
    faithfulness_score: float
    latency_ms: float
    created_at: str


@router.get("/audit", response_model=List[AuditEntry])
def get_audit_log(
    limit: int = 100,
    db: Session = Depends(get_db),
    _: User = Depends(require_role("admin")),
):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        AuditEntry(
            id=entry.id,
            user_id=entry.user_id,
            query=entry.query,
            answer=entry.answer[:200],
            grounded=entry.grounded,
            abstained=entry.abstained,
            faithfulness_score=entry.faithfulness_score,
            latency_ms=entry.latency_ms,
            created_at=str(entry.created_at),
        )
        for entry in logs
    ]


@router.get("/gaps")
def get_knowledge_gaps(
    db: Session = Depends(get_db),
    _: User = Depends(require_role("admin")),
) -> Dict[str, Any]:
    # Get queries that resulted in abstention
    unanswered = [
        entry.query
        for entry in db.query(AuditLog).filter(AuditLog.abstained).limit(200).all()
    ]
    from app.analytics.gaps import cluster_unanswered_queries

    clusters = cluster_unanswered_queries(unanswered)
    return {"total_unanswered": len(unanswered), "clusters": clusters}


@router.get("/contradictions")
def get_contradictions(
    db: Session = Depends(get_db),
    _: User = Depends(require_role("admin")),
) -> Dict[str, Any]:
    from app.analytics.gaps import detect_contradictions
    from app.retrieval.vector_store import get_vector_store

    store = get_vector_store()
    if hasattr(store, "scroll_all"):
        chunks = store.scroll_all(limit=100)
        contradictions = detect_contradictions(chunks)
        return {"contradictions": contradictions}
    if hasattr(store, "_payloads"):
        chunks = [
            {"chunk_id": cid, "payload": payload}
            for cid, payload in zip(store._ids[:100], store._payloads[:100])
        ]
        contradictions = detect_contradictions(chunks)
        return {"contradictions": contradictions}
    return {"contradictions": []}
