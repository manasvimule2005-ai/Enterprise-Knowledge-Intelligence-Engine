"""Feedback router: thumbs up/down."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import Feedback, User
from app.db.session import get_db

router = APIRouter(prefix="/feedback", tags=["feedback"])


class FeedbackRequest(BaseModel):
    query: str
    answer: str
    rating: int  # 1 or -1
    comment: str = ""


@router.post("", status_code=201)
def submit_feedback(
    req: FeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if req.rating not in (1, -1):
        from fastapi import HTTPException
        raise HTTPException(400, detail="Rating must be 1 or -1")
    fb = Feedback(
        user_id=current_user.id,
        query=req.query,
        answer=req.answer[:2000],
        rating=req.rating,
        comment=req.comment,
    )
    db.add(fb)
    db.commit()
    return {"id": fb.id}
