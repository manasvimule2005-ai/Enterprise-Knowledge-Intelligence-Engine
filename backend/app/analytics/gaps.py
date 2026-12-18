"""Analytics: knowledge-gap clustering, contradiction detection, freshness."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List

from app.core.logging import get_logger
from app.retrieval.embedder import get_embedder

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Knowledge Gap Clustering
# ---------------------------------------------------------------------------

def cluster_unanswered_queries(
    queries: List[str],
    n_clusters: int = 5,
) -> List[Dict[str, Any]]:
    """Cluster unanswered/abstained queries to identify knowledge gaps.

    Uses KMeans on embeddings; falls back to keyword grouping.
    """
    if not queries:
        return []

    try:
        import numpy as np
        from sklearn.cluster import KMeans
        from sklearn.preprocessing import normalize

        embedder = get_embedder()
        embeddings = embedder.embed(queries)
        matrix = normalize(np.array(embeddings))

        k = min(n_clusters, len(queries))
        kmeans = KMeans(n_clusters=k, random_state=42, n_init="auto")
        labels = kmeans.fit_predict(matrix)

        clusters: Dict[int, List[str]] = defaultdict(list)
        for query, label in zip(queries, labels):
            clusters[int(label)].append(query)

        return [
            {
                "cluster_id": cid,
                "representative": _pick_representative(qs),
                "queries": qs,
                "size": len(qs),
            }
            for cid, qs in clusters.items()
        ]
    except ImportError:
        log.warning("sklearn_missing", advice="pip install scikit-learn")
        return _keyword_cluster(queries, n_clusters)


def _pick_representative(queries: List[str]) -> str:
    """Pick the most centroid-like query (longest as proxy)."""
    return max(queries, key=len)


def _keyword_cluster(queries: List[str], k: int) -> List[Dict[str, Any]]:
    """Simple keyword-based grouping fallback."""
    groups: Dict[str, List[str]] = defaultdict(list)
    for q in queries:
        key = q.split()[0].lower() if q.split() else "misc"
        groups[key].append(q)
    result = []
    for i, (key, qs) in enumerate(list(groups.items())[:k]):
        result.append({"cluster_id": i, "representative": qs[0], "queries": qs, "size": len(qs)})
    return result


# ---------------------------------------------------------------------------
# Contradiction Detection
# ---------------------------------------------------------------------------

def detect_contradictions(
    chunks: List[Dict[str, Any]],
    similarity_threshold: float = 0.75,
) -> List[Dict[str, Any]]:
    """Detect pairs of chunks that may contradict each other.

    Heuristic: high semantic similarity + different document + date.
    """
    if len(chunks) < 2:
        return []

    contradictions = []
    texts = [c.get("payload", {}).get("text", "") for c in chunks]

    try:
        import numpy as np
        from sklearn.metrics.pairwise import cosine_similarity

        embedder = get_embedder()
        embeddings = np.array(embedder.embed(texts))
        sim_matrix = cosine_similarity(embeddings)

        for i in range(len(chunks)):
            for j in range(i + 1, len(chunks)):
                if sim_matrix[i][j] < similarity_threshold:
                    continue
                doc_i = chunks[i].get("payload", {}).get("document_id", "")
                doc_j = chunks[j].get("payload", {}).get("document_id", "")
                if doc_i == doc_j:
                    continue
                # Check for negation signals
                text_i = texts[i].lower()
                text_j = texts[j].lower()
                if _has_negation_conflict(text_i, text_j):
                    contradictions.append({
                        "chunk_a": chunks[i].get("chunk_id"),
                        "chunk_b": chunks[j].get("chunk_id"),
                        "similarity": float(sim_matrix[i][j]),
                        "text_a": texts[i][:200],
                        "text_b": texts[j][:200],
                        "doc_a": doc_i,
                        "doc_b": doc_j,
                    })
    except ImportError:
        log.warning("sklearn_missing_for_contradictions")

    return contradictions


_NEGATION_WORDS = {"not", "no", "never", "prohibited", "forbidden", "disallowed", "cannot", "must not"}


def _has_negation_conflict(text_a: str, text_b: str) -> bool:
    """Very coarse heuristic: one text has negation words, the other doesn't."""
    neg_a = any(w in text_a.split() for w in _NEGATION_WORDS)
    neg_b = any(w in text_b.split() for w in _NEGATION_WORDS)
    return neg_a != neg_b
