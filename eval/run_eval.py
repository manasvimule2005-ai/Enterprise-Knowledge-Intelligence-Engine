"""CLI evaluation harness: delegates to app.eval.runner and enforces CI gates."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from app.db.session import db_session, init_db
from app.eval.runner import execute_evaluation


def main() -> None:
    print("=== Enterprise Knowledge Intelligence Engine — Evaluation ===\n")
    init_db()
    with db_session() as db:
        result = execute_evaluation(db=db)

    print(result["markdown_report"])

    leaks = result["security"]["leaks_detected"]
    r5 = result["ablation"]["hybrid_rerank"]["r@5"]
    if leaks > 0:
        print("FAIL: Leakage detected!")
        sys.exit(1)
    if r5 < 0.3:
        print(f"FAIL: Recall@5 ({r5:.3f}) below threshold (0.3)")
        sys.exit(1)
    print("All eval gates passed.")


if __name__ == "__main__":
    main()
