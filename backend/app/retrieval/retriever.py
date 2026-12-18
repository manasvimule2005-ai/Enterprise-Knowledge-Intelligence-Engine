"""High-level retrieval orchestrator.

Runs BM25 + dense search in parallel, merges with RRF, then applies
the cross-encoder reranker.  ACL filters are applied inside each sub-search.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.core.logging import get_logger
from app.retrieval.acl import build_acl_filters
from app.retrieval.bm25 import get_bm25_index
from app.retrieval.embedder import get_embedder
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.reranker import get_reranker
from app.retrieval.vector_store import get_vector_store

log = get_logger(__name__)
settings = get_settings()


def retrieve(
    query: str,
    role: str,
    department: str,
    extra_departments: Optional[List[str]] = None,
    top_k: Optional[int] = None,
    use_reranker: bool = True,
    use_bm25: bool = True,
    use_dense: bool = True,
) -> List[Dict[str, Any]]:
    """Full hybrid retrieval pipeline returning reranked chunks.

    Returns list of dicts: {chunk_id, score, payload, rerank_score}.
    ACL is enforced before ranking — no post-filter.
    """
    top_k = top_k or settings.RERANKER_TOP_K
    pool_k = settings.RETRIEVAL_TOP_K  # larger pre-rerank pool
    acl = build_acl_filters(role, department, extra_departments)

    ranked_lists: List[List[Dict[str, Any]]] = []

    # Dense retrieval
    if use_dense:
        try:
            query_vec = get_embedder().embed_one(query)
            dense_results = get_vector_store().search(
                query_vector=query_vec,
                top_k=pool_k,
                **acl,
            )
            ranked_lists.append(
                [{"chunk_id": r.chunk_id, "score": r.score, "payload": r.payload} for r in dense_results]
            )
        except Exception as exc:
            log.warning("dense_retrieval_failed", error=str(exc))

    # BM25 retrieval
    if use_bm25:
        try:
            bm25_results = get_bm25_index().search(query=query, top_k=pool_k, **acl)
            ranked_lists.append(bm25_results)
        except Exception as exc:
            log.warning("bm25_retrieval_failed", error=str(exc))

    if not ranked_lists:
        return []

    # Fuse
    if len(ranked_lists) == 1:
        fused = ranked_lists[0][:pool_k]
    else:
        fused = reciprocal_rank_fusion(ranked_lists)[:pool_k]

    # Rerank
    if use_reranker:
        fused = get_reranker().rerank(query=query, candidates=fused, top_k=top_k)
    else:
        fused = fused[:top_k]

    return fused
