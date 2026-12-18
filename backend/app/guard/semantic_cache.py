"""Semantic cache: cache answers by query-embedding similarity.

Cache entries are scoped by (role, department) permission set so a cache hit
for one user can NEVER be served to a user with different permissions.
This is critical for security.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)
settings = get_settings()


@dataclass
class CacheEntry:
    query: str
    answer: str
    citations: List[Dict[str, Any]]
    faithfulness_score: float
    created_at: float = field(default_factory=time.time)
    hits: int = 0


class SemanticCache:
    def __init__(
        self,
        threshold: float = settings.CACHE_SIMILARITY_THRESHOLD,
        max_size: int = settings.CACHE_MAX_SIZE,
    ) -> None:
        self.threshold = threshold
        self.max_size = max_size
        # Key: permission_key → list of (embedding, CacheEntry)
        self._store: Dict[str, List[Tuple[List[float], CacheEntry]]] = {}

    def _permission_key(self, role: str, department: str) -> str:
        raw = f"{role}:{department}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def lookup(
        self, query_embedding: List[float], role: str, department: str
    ) -> Optional[CacheEntry]:
        key = self._permission_key(role, department)
        entries = self._store.get(key, [])
        if not entries:
            return None

        q = np.array(query_embedding, dtype=np.float32)
        q /= np.linalg.norm(q) + 1e-9

        best_score = -1.0
        best_entry = None
        for emb, entry in entries:
            v = np.array(emb, dtype=np.float32)
            v /= np.linalg.norm(v) + 1e-9
            score = float(np.dot(q, v))
            if score > best_score:
                best_score = score
                best_entry = entry

        if best_score >= self.threshold and best_entry is not None:
            best_entry.hits += 1
            log.info("cache_hit", score=best_score, query=best_entry.query[:50])
            return best_entry
        return None

    def put(
        self,
        query_embedding: List[float],
        answer: str,
        citations: List[Dict[str, Any]],
        faithfulness_score: float,
        query: str,
        role: str,
        department: str,
    ) -> None:
        key = self._permission_key(role, department)
        if key not in self._store:
            self._store[key] = []
        entries = self._store[key]

        # Evict oldest if full
        if len(entries) >= self.max_size:
            entries.sort(key=lambda x: x[1].created_at)
            entries.pop(0)

        entries.append(
            (
                query_embedding,
                CacheEntry(
                    query=query,
                    answer=answer,
                    citations=citations,
                    faithfulness_score=faithfulness_score,
                ),
            )
        )

    def stats(self) -> Dict[str, Any]:
        total = sum(len(v) for v in self._store.values())
        return {"total_entries": total, "permission_buckets": len(self._store)}


_cache: Optional[SemanticCache] = None


def get_semantic_cache() -> SemanticCache:
    global _cache  # noqa: PLW0603
    if _cache is None:
        _cache = SemanticCache()
    return _cache
