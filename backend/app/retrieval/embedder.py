"""Embedding module wrapping sentence-transformers.

The model is selected via EMBEDDING_MODEL env var so it's swappable without
code changes.  Embeddings are normalised (unit length) for cosine similarity.
"""
from __future__ import annotations

from functools import lru_cache
from typing import List

import numpy as np

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)
settings = get_settings()


class Embedder:
    def __init__(self, model_name: str, device: str = "cpu") -> None:
        self.model_name = model_name
        self.device = device
        self._model = None

    def _load(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer

                log.info("loading_embedding_model", model=self.model_name)
                self._model = SentenceTransformer(self.model_name, device=self.device)
            except ImportError:
                log.warning("sentence_transformers_missing")
                self._model = None
        return self._model

    def embed(self, texts: List[str]) -> List[List[float]]:
        """Return L2-normalised embeddings."""
        model = self._load()
        if model is None:
            # Fallback: deterministic hash-based vectors (for testing only)
            log.warning("using_hash_embeddings")
            return [_hash_embed(t) for t in texts]

        batch = settings.EMBEDDING_BATCH_SIZE
        all_embs = []
        for i in range(0, len(texts), batch):
            slice_ = texts[i : i + batch]
            embs = model.encode(slice_, normalize_embeddings=True, show_progress_bar=False)
            all_embs.extend(embs.tolist())
        return all_embs

    def embed_one(self, text: str) -> List[float]:
        return self.embed([text])[0]


def _hash_embed(text: str, dim: int = 384) -> List[float]:
    """Deterministic pseudo-embedding from text hash (testing fallback)."""
    rng = np.random.default_rng(abs(hash(text)) % (2**32))
    vec = rng.standard_normal(dim).astype(np.float32)
    vec /= np.linalg.norm(vec) + 1e-9
    return vec.tolist()


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    return Embedder(settings.EMBEDDING_MODEL, settings.EMBEDDING_DEVICE)
