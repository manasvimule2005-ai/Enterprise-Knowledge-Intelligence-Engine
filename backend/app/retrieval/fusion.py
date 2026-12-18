"""Reciprocal Rank Fusion (RRF) for merging dense and BM25 ranked lists.

RRF(d) = Σ 1 / (k + rank_i(d))

where k=60 is a constant that dampens the effect of very high ranks.
"""
from __future__ import annotations

from typing import Any, Dict, List


def reciprocal_rank_fusion(
    lists: List[List[Dict[str, Any]]],
    k: int = 60,
    id_key: str = "chunk_id",
) -> List[Dict[str, Any]]:
    """Fuse multiple ranked lists via RRF.

    Args:
        lists: Each element is a ranked list of dicts that must contain `id_key`.
        k: RRF constant (default 60).
        id_key: Dict key used as unique identifier.

    Returns:
        Merged and re-ranked list sorted by descending RRF score.
    """
    scores: Dict[str, float] = {}
    payloads: Dict[str, Any] = {}

    for ranked_list in lists:
        for rank, item in enumerate(ranked_list, start=1):
            cid = item[id_key]
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
            if cid not in payloads:
                payloads[cid] = item.get("payload", {})

    merged = [
        {"chunk_id": cid, "score": score, "payload": payloads[cid]}
        for cid, score in sorted(scores.items(), key=lambda x: x[1], reverse=True)
    ]
    return merged
