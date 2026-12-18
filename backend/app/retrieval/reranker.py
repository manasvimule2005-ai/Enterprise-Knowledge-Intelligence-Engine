"""Cross-encoder reranker for final precision pass.

Uses cross-encoder/ms-marco-MiniLM-L-6-v2 or the configured model.
Falls back to returning the input list unchanged if the model is unavailable.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any, Dict, List

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)
settings = get_settings()


class CrossEncoderReranker:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model = None

    def _load(self):
        if self._model is None:
            try:
                from sentence_transformers import CrossEncoder

                log.info("loading_reranker", model=self.model_name)
                self._model = CrossEncoder(self.model_name)
            except ImportError:
                log.warning("sentence_transformers_missing")
            except Exception as exc:
                log.warning("reranker_load_failed", error=str(exc))
        return self._model

    def rerank(
        self,
        query: str,
        candidates: List[Dict[str, Any]],
        top_k: int | None = None,
    ) -> List[Dict[str, Any]]:
        """Rerank candidates by cross-encoder score.

        Args:
            query: Original query string.
            candidates: List of dicts with 'chunk_id', 'score', 'payload'.
            top_k: Maximum results to return.

        Returns:
            Reranked list (descending score).
        """
        model = self._load()
        top_k = top_k or settings.RERANKER_TOP_K

        if model is None or not candidates:
            return candidates[:top_k]

        texts = [c.get("payload", {}).get("text", "") for c in candidates]
        pairs = [(query, t) for t in texts]

        try:
            scores = model.predict(pairs, show_progress_bar=False)
            for item, score in zip(candidates, scores):
                item["rerank_score"] = float(score)
            candidates.sort(key=lambda x: x.get("rerank_score", 0.0), reverse=True)
        except Exception as exc:
            log.warning("reranker_predict_failed", error=str(exc))

        return candidates[:top_k]


@lru_cache(maxsize=1)
def get_reranker() -> CrossEncoderReranker:
    return CrossEncoderReranker(settings.RERANKER_MODEL)
