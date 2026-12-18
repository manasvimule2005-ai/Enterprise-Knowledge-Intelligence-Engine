"""Vector store abstraction: Qdrant (primary) with in-memory fallback.

The in-memory store is used automatically when Qdrant is unreachable or
USE_IN_MEMORY_VECTOR=true.  Both implement the same interface so the rest of
the application is unaware of which backend is running.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)
settings = get_settings()

VECTOR_DIM = 384  # bge-small-en-v1.5


@dataclass
class SearchResult:
    chunk_id: str
    score: float
    payload: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# In-memory fallback
# ---------------------------------------------------------------------------

class InMemoryVectorStore:
    """Simple brute-force cosine similarity store. Thread-safe reads only."""

    def __init__(self) -> None:
        self._ids: List[str] = []
        self._vectors: List[List[float]] = []
        self._payloads: List[Dict[str, Any]] = []

    def upsert(self, chunk_id: str, embedding: List[float], payload: Dict[str, Any]) -> None:
        if chunk_id in self._ids:
            idx = self._ids.index(chunk_id)
            self._vectors[idx] = embedding
            self._payloads[idx] = payload
        else:
            self._ids.append(chunk_id)
            self._vectors.append(embedding)
            self._payloads.append(payload)

    def search(
        self,
        query_vector: List[float],
        top_k: int,
        department_filter: Optional[List[str]] = None,
        confidentiality_filter: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        if not self._vectors:
            return []

        q = np.array(query_vector, dtype=np.float32)
        q /= np.linalg.norm(q) + 1e-9

        scores = []
        for i, (vec, payload) in enumerate(zip(self._vectors, self._payloads)):
            # --- ACL filter BEFORE scoring ---
            if department_filter and payload.get("department") not in department_filter:
                continue
            if confidentiality_filter and payload.get("confidentiality") not in confidentiality_filter:
                continue

            v = np.array(vec, dtype=np.float32)
            v /= np.linalg.norm(v) + 1e-9
            score = float(np.dot(q, v))
            scores.append((score, i))

        scores.sort(key=lambda x: x[0], reverse=True)
        results = []
        for score, idx in scores[:top_k]:
            results.append(
                SearchResult(
                    chunk_id=self._ids[idx],
                    score=score,
                    payload=self._payloads[idx],
                )
            )
        return results

    def delete(self, chunk_ids: List[str]) -> None:
        for cid in chunk_ids:
            if cid in self._ids:
                idx = self._ids.index(cid)
                self._ids.pop(idx)
                self._vectors.pop(idx)
                self._payloads.pop(idx)

    def count(self) -> int:
        return len(self._ids)


# ---------------------------------------------------------------------------
# Qdrant backend
# ---------------------------------------------------------------------------

class QdrantVectorStore:
    def __init__(
        self,
        url: Optional[str] = None,
        collection: str = "knowledge",
        path: Optional[str] = None,
    ) -> None:
        self._url = url
        self._path = path
        self._collection = collection
        self._client = None

    def _get_client(self):
        if self._client is None:
            from qdrant_client import QdrantClient
            from qdrant_client.models import Distance, VectorParams

            if self._url:
                self._client = QdrantClient(url=self._url, timeout=5)
            else:
                Path(self._path or "./qdrant_data").mkdir(parents=True, exist_ok=True)
                self._client = QdrantClient(path=self._path or "./qdrant_data")
            try:
                self._client.get_collection(self._collection)
            except Exception:
                self._client.create_collection(
                    self._collection,
                    vectors_config=VectorParams(size=VECTOR_DIM, distance=Distance.COSINE),
                )
        return self._client

    def upsert(self, chunk_id: str, embedding: List[float], payload: Dict[str, Any]) -> None:
        from qdrant_client.models import PointStruct

        client = self._get_client()
        client.upsert(
            collection_name=self._collection,
            points=[
                PointStruct(
                    id=_chunk_uuid(chunk_id),
                    vector=embedding,
                    payload={**payload, "chunk_id": chunk_id},
                )
            ],
        )

    def search(
        self,
        query_vector: List[float],
        top_k: int,
        department_filter: Optional[List[str]] = None,
        confidentiality_filter: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        from qdrant_client.models import FieldCondition, Filter, MatchAny

        conditions = []
        if department_filter:
            conditions.append(FieldCondition(key="department", match=MatchAny(any=department_filter)))
        if confidentiality_filter:
            conditions.append(FieldCondition(key="confidentiality", match=MatchAny(any=confidentiality_filter)))

        query_filter = Filter(must=conditions) if conditions else None

        client = self._get_client()
        response = client.query_points(
            collection_name=self._collection,
            query=query_vector,
            limit=top_k,
            query_filter=query_filter,
            with_payload=True,
        )
        return [
            SearchResult(
                chunk_id=(h.payload or {}).get("chunk_id", str(h.id)),
                score=float(h.score),
                payload=h.payload or {},
            )
            for h in response.points
        ]

    def delete(self, chunk_ids: List[str]) -> None:
        from qdrant_client.models import PointIdsList

        if not chunk_ids:
            return
        client = self._get_client()
        client.delete(
            collection_name=self._collection,
            points_selector=PointIdsList(points=[_chunk_uuid(cid) for cid in chunk_ids]),
        )

    def count(self) -> int:
        client = self._get_client()
        info = client.get_collection(self._collection)
        return int(info.points_count or 0)

    def scroll_all(self, limit: int = 100) -> List[Dict[str, Any]]:
        client = self._get_client()
        points, _ = client.scroll(collection_name=self._collection, limit=limit, with_payload=True)
        return [
            {"chunk_id": (p.payload or {}).get("chunk_id", str(p.id)), "payload": p.payload or {}}
            for p in points
        ]


def _chunk_uuid(s: str) -> str:
    """Deterministic UUID string from chunk ID for Qdrant."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, s))


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

_store: Optional[InMemoryVectorStore | QdrantVectorStore] = None


def get_vector_store() -> InMemoryVectorStore | QdrantVectorStore:
    global _store  # noqa: PLW0603
    if _store is not None:
        return _store

    if settings.USE_IN_MEMORY_VECTOR:
        log.info("vector_store", backend="in_memory")
        _store = InMemoryVectorStore()
        return _store

    # Try Qdrant (remote URL or persistent local path); fall back to in-memory
    try:
        candidate = QdrantVectorStore(
            url=settings.QDRANT_URL,
            path=settings.QDRANT_PATH,
            collection=settings.QDRANT_COLLECTION,
        )
        candidate._get_client()
        log.info(
            "vector_store",
            backend="qdrant",
            url=settings.QDRANT_URL or f"local:{settings.QDRANT_PATH}",
        )
        _store = candidate
    except Exception as exc:
        log.warning("qdrant_unavailable", error=str(exc), fallback="in_memory")
        _store = InMemoryVectorStore()
    return _store
