"""Eval router: trigger, store, and retrieve structured evaluation results."""
from __future__ import annotations

import json
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.db.models import EvalRun, User
from app.db.session import get_db
from app.eval.runner import RESULTS_JSON_PATH, RESULTS_MD_PATH, execute_evaluation

router = APIRouter(prefix="/eval", tags=["eval"])


def _serialize_run(run: EvalRun, include_questions: bool = True) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "id": run.id,
        "run_label": run.run_label,
        "created_at": run.created_at.isoformat() if run.created_at else "",
        "dataset_size": run.dataset_size,
        "llm_provider": run.llm_provider,
        "embed_model": run.embed_model,
        "ablation": run.ablation_json or {},
        "rag_metrics": run.rag_metrics_json or {},
        "security": run.security_json or {},
        "duration_seconds": run.duration_seconds,
        "markdown_report": run.markdown_report or "",
        "exists": True,
    }
    if include_questions:
        data["per_question"] = run.per_question_json or []
    return data


@router.get("/latest")
def get_latest_results(db: Session = Depends(get_db)) -> Dict[str, Any]:
    latest = db.query(EvalRun).order_by(EvalRun.created_at.desc()).first()
    if latest is not None:
        return _serialize_run(latest, include_questions=True)

    if RESULTS_JSON_PATH.exists():
        try:
            data = json.loads(RESULTS_JSON_PATH.read_text(encoding="utf-8"))
            data["exists"] = True
            return data
        except Exception:
            pass

    if RESULTS_MD_PATH.exists():
        content = RESULTS_MD_PATH.read_text(encoding="utf-8")
        return {"content": content, "markdown_report": content, "exists": True}

    return {
        "content": "No evaluation results yet. Run POST /eval/run.",
        "markdown_report": "",
        "exists": False,
    }


@router.get("/history")
def get_eval_history(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    runs = db.query(EvalRun).order_by(EvalRun.created_at.desc()).limit(20).all()
    return [_serialize_run(r, include_questions=False) for r in runs]


@router.get("/runs/{run_id}")
def get_eval_run(
    run_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    run = db.query(EvalRun).filter(EvalRun.id == run_id).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    return _serialize_run(run, include_questions=True)


@router.post("/run")
def run_evaluation(
    _: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return execute_evaluation(db=db)
