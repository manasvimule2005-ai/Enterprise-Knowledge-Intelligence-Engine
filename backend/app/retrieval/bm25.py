"""BM25 index with ACL-aware filtering.

Uses rank-bm25 for the BM25 implementation.  Maintains its own document store
in memory (or falls back to a simple term-frequency approach if the library is
missing).  ACL filters are applied before scoring, not after.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.core.logging import get_logger

log = get_logger(__name__)

TokenizedDoc = List[str]


def _tokenize(text: str) -> TokenizedDoc:
    return re.findall(r"\b\w+\b", text.lower())


class BM25Index:
    """Wrapper around rank_bm25.BM25Okapi with ACL-aware search."""

    def __init__(self) -> None:
        self._ids: List[str] = []
        self._payloads: List[Dict[str, Any]] = []
        self._tokenized: List[TokenizedDoc] = []
        self._bm25 = None  # rebuilt on each add batch

    def add_documents(
        self,
        ids: List[str],
        texts: List[str],
        payloads: List[Dict[str, Any]],
    ) -> None:
        for id_, text, payload in zip(ids, texts, payloads):
            if id_ not in self._ids:
                self._ids.append(id_)
                self._tokenized.append(_tokenize(text))
                self._payloads.append(payload)
        self._rebuild()

    def remove_documents(self, ids: List[str]) -> None:
        to_remove = set(ids)
        keep = [i for i, id_ in enumerate(self._ids) if id_ not in to_remove]
        self._ids = [self._ids[i] for i in keep]
        self._tokenized = [self._tokenized[i] for i in keep]
        self._payloads = [self._payloads[i] for i in keep]
        self._rebuild()

    def _rebuild(self) -> None:
        if not self._tokenized:
            self._bm25 = None
            return
        try:
            from rank_bm25 import BM25Okapi

            self._bm25 = BM25Okapi(self._tokenized)
        except ImportError:
            log.warning("rank_bm25_missing", advice="pip install rank-bm25")
            self._bm25 = None

    def search(
        self,
        query: str,
        top_k: int,
        department_filter: Optional[List[str]] = None,
        confidentiality_filter: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Return top-k results as list of dicts with chunk_id and score."""
        if not self._ids:
            return []

        q_tokens = _tokenize(query)

        if self._bm25 is not None:
            raw_scores = self._bm25.get_scores(q_tokens)
        else:
            # TF fallback
            raw_scores = [self._tf_score(q_tokens, i) for i in range(len(self._ids))]

        scored = []
        for i, (cid, payload, score) in enumerate(zip(self._ids, self._payloads, raw_scores)):
            # ACL filter BEFORE ranking
            if department_filter and payload.get("department") not in department_filter:
                continue
            if confidentiality_filter and payload.get("confidentiality") not in confidentiality_filter:
                continue
            scored.append({"chunk_id": cid, "score": float(score), "payload": payload})

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def _tf_score(self, query_tokens: TokenizedDoc, doc_idx: int) -> float:
        doc = self._tokenized[doc_idx]
        return sum(doc.count(t) for t in query_tokens) / (len(doc) + 1)


_bm25_index: Optional[BM25Index] = None


def get_bm25_index() -> BM25Index:
    global _bm25_index  # noqa: PLW0603
    if _bm25_index is None:
        _bm25_index = BM25Index()
    return _bm25_index
