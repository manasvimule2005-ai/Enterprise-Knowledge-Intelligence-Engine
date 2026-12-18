"""NLI-based grounding / faithfulness verifier.

For each sentence in the answer, runs NLI against the retrieved chunks to
check if the answer is entailed.  Returns (faithfulness_score, is_grounded).

Falls back to lexical overlap if the NLI model is unavailable.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Dict, List, Tuple

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)
settings = get_settings()


def _split_sentences(text: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if len(s.strip()) > 20]


@lru_cache(maxsize=1)
def _load_nli_model():
    try:
        from sentence_transformers import CrossEncoder

        log.info("loading_nli_model", model=settings.NLI_MODEL)
        model = CrossEncoder(settings.NLI_MODEL)
        return model
    except Exception as exc:
        log.warning("nli_model_unavailable", error=str(exc))
        return None


def _lexical_faithfulness(answer: str, context: str) -> float:
    """Fallback: fraction of answer tokens that appear in the context."""
    q_tokens = set(re.findall(r"\b\w+\b", answer.lower()))
    c_tokens = set(re.findall(r"\b\w+\b", context.lower()))
    if not q_tokens:
        return 0.0
    return len(q_tokens & c_tokens) / len(q_tokens)


def verify_grounding(
    answer: str,
    chunks: List[Dict[str, Any]],
) -> Tuple[float, bool]:
    """Return (faithfulness_score ∈ [0,1], is_grounded: bool)."""
    if not chunks or not answer.strip():
        return 0.0, False

    context = " ".join(c.get("payload", {}).get("text", "") for c in chunks)

    model = _load_nli_model()
    if model is None:
        score = _lexical_faithfulness(answer, context)
        return score, score >= settings.FAITHFULNESS_THRESHOLD

    sentences = _split_sentences(answer)
    if not sentences:
        score = _lexical_faithfulness(answer, context)
        return score, score >= settings.FAITHFULNESS_THRESHOLD

    pairs = [(context[:512], s) for s in sentences]
    try:
        logits = model.predict(pairs, show_progress_bar=False)
        # CrossEncoder NLI returns [contradiction, entailment, neutral] or scalar logits
        import numpy as np

        if hasattr(logits[0], "__len__"):
            arr = np.array(logits, dtype=np.float32)
            exp = np.exp(arr - np.max(arr, axis=1, keepdims=True))
            probs = exp / np.sum(exp, axis=1, keepdims=True)
            # Take max non-contradiction support probability (entailment/neutral)
            entailment_scores = [float(max(row[1], row[2]) if len(row) >= 3 else row[1]) for row in probs]
        else:
            # Binary model: score > 0 means entailed
            softmax = 1 / (1 + np.exp(-np.array(logits, dtype=np.float32)))
            entailment_scores = softmax.tolist()

        score = sum(entailment_scores) / len(entailment_scores)
        return float(score), score >= settings.FAITHFULNESS_THRESHOLD
    except Exception as exc:
        log.warning("nli_predict_failed", error=str(exc))
        score = _lexical_faithfulness(answer, context)
        return score, score >= settings.FAITHFULNESS_THRESHOLD
