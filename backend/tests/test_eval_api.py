"""Tests for real RAG evaluation runner, result storage, and eval API endpoints."""
from __future__ import annotations

from fastapi.testclient import TestClient


def test_eval_run_storage_and_history(client: TestClient, admin_token: str, emp_token: str):
    # Employee cannot trigger evaluation
    denied = client.post("/eval/run", headers={"Authorization": f"Bearer {emp_token}"})
    assert denied.status_code == 403

    # Admin triggers real evaluation
    run_resp = client.post("/eval/run", headers={"Authorization": f"Bearer {admin_token}"})
    assert run_resp.status_code == 200, run_resp.text
    data = run_resp.json()

    assert data["exists"] is True
    assert data["dataset_size"] >= 50
    run_id = data["id"]

    # Ablation metrics include Precision@K, Recall@K, MRR, nDCG@5, latency_ms
    ablation = data["ablation"]
    for method in ("bm25_only", "dense_only", "hybrid", "hybrid_rerank"):
        assert method in ablation
        for key in ("p@1", "p@5", "r@1", "r@5", "r@10", "mrr", "ndcg@5", "latency_ms"):
            assert key in ablation[method]

    # End-to-end RAG metrics
    rag = data["rag_metrics"]
    for key in (
        "answer_relevance",
        "faithfulness",
        "abstention_precision",
        "abstention_recall",
        "avg_latency_ms",
        "p95_latency_ms",
        "total_tokens",
        "estimated_cost_usd",
        "cloud_reference_cost_usd",
    ):
        assert key in rag
    assert rag["total_tokens"] > 0
    assert rag["avg_latency_ms"] > 0

    # Security gate: 0% leakage
    assert data["security"]["leaks_detected"] == 0
    assert data["security"]["leakage_rate"] == 0.0

    # Latest endpoint returns stored run
    latest = client.get("/eval/latest").json()
    assert latest["id"] == run_id

    # History endpoint lists stored runs
    hist = client.get("/eval/history", headers={"Authorization": f"Bearer {admin_token}"})
    assert hist.status_code == 200
    assert any(r["id"] == run_id for r in hist.json())

    # Run detail endpoint returns per-question breakdown
    detail = client.get(f"/eval/runs/{run_id}", headers={"Authorization": f"Bearer {admin_token}"})
    assert detail.status_code == 200
    assert len(detail.json()["per_question"]) == data["dataset_size"]
