"""Metrics router: Prometheus /metrics and /health endpoints."""
from __future__ import annotations

import time

from fastapi import APIRouter, Response

router = APIRouter(tags=["ops"])

_start_time = time.time()

# Simple in-memory counters (Prometheus client library optional)
_metrics: dict = {
    "requests_total": 0,
    "ask_total": 0,
    "abstain_total": 0,
    "cache_hits_total": 0,
    "latency_sum_ms": 0.0,
}


def record_ask(latency_ms: float, abstained: bool, cached: bool) -> None:
    _metrics["ask_total"] += 1
    _metrics["requests_total"] += 1
    _metrics["latency_sum_ms"] += latency_ms
    if abstained:
        _metrics["abstain_total"] += 1
    if cached:
        _metrics["cache_hits_total"] += 1


@router.get("/health")
def health():
    return {
        "status": "healthy",
        "uptime_s": round(time.time() - _start_time, 1),
        "version": "1.0.0",
    }


@router.get("/metrics")
def metrics():
    total = _metrics["ask_total"] or 1
    text = (
        "# HELP eke_requests_total Total HTTP requests\n"
        f"eke_requests_total {_metrics['requests_total']}\n"
        "# HELP eke_ask_total Total /ask requests\n"
        f"eke_ask_total {_metrics['ask_total']}\n"
        "# HELP eke_abstain_total Total abstentions\n"
        f"eke_abstain_total {_metrics['abstain_total']}\n"
        "# HELP eke_cache_hits_total Semantic cache hits\n"
        f"eke_cache_hits_total {_metrics['cache_hits_total']}\n"
        "# HELP eke_abstain_rate Abstain rate\n"
        f"eke_abstain_rate {_metrics['abstain_total'] / total:.4f}\n"
        "# HELP eke_avg_latency_ms Average latency\n"
        f"eke_avg_latency_ms {_metrics['latency_sum_ms'] / total:.1f}\n"
    )
    return Response(content=text, media_type="text/plain")
