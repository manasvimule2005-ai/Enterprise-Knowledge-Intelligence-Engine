"""Extractive LLM fallback: works with no external service.

Finds the sentence in the retrieved chunks that is most relevant to the
question using simple TF-IDF / cosine similarity and returns it as the answer.
This guarantees the system is always functional, even offline.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Dict, Iterator, List

from app.llm.base import BaseLLM, LLMResponse

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "in", "of", "for", "and", "or", "to", "do", "does", "did", "what",
    "how", "why", "when", "where", "who", "which", "can", "could", "would",
    "should", "will", "with", "on", "at", "by", "from", "as", "it", "this",
    "that", "i", "me", "my", "we", "our", "you", "your",
}

_DOC_HEADER_RE = re.compile(r"^\[Doc:[^\]]*\]$", re.MULTILINE)
_META_LINE_RE = re.compile(r"^(?:---+|Department:\s*[^|\n]+\|[^\n]+)$", re.MULTILINE)


def _tokenize(text: str) -> List[str]:
    return re.findall(r"\b\w+\b", text.lower())


def _tfidf_score(query_tokens: List[str], text_tokens: List[str]) -> float:
    if not text_tokens or not query_tokens:
        return 0.0
    tf = Counter(text_tokens)
    hits = sum(1.0 for t in set(query_tokens) if tf.get(t, 0) > 0)
    freq = sum(tf.get(t, 0) for t in query_tokens)
    return (hits * 2.0 + freq) / (len(text_tokens) ** 0.5 + 1.0)


def _clean_context(raw_system: str) -> str:
    if "Context:\n" in raw_system:
        raw_system = raw_system.split("Context:\n", 1)[1]
    cleaned = _DOC_HEADER_RE.sub("", raw_system)
    cleaned = _META_LINE_RE.sub("", cleaned)
    cleaned = re.sub(r"#{1,4}\s+", "", cleaned)
    return cleaned.strip()


class ExtractiveLLM(BaseLLM):
    """Return the most relevant sentence(s) from provided context."""

    model_name = "extractive-fallback"

    def complete(self, messages: List[Dict[str, str]], **kwargs) -> LLMResponse:
        user_msg = ""
        system_msg = ""
        for m in messages:
            if m["role"] == "user":
                user_msg = m["content"]
            if m["role"] == "system":
                system_msg = m["content"]

        # If called for query decomposition, return the user query directly
        if "query decomposition" in system_msg.lower():
            return LLMResponse(
                text=user_msg.strip(),
                model=self.model_name,
                prompt_tokens=self._count_tokens(system_msg + user_msg),
                completion_tokens=self._count_tokens(user_msg),
            )

        context = _clean_context(system_msg)
        raw_q_tokens = _tokenize(user_msg)
        query_tokens = [t for t in raw_q_tokens if t not in _STOPWORDS] or raw_q_tokens

        # Split context into clean sentences
        raw_sentences = re.split(r"(?<=[.!?])\s+|\n+", context)
        sentences = [s.strip() for s in raw_sentences if len(s.strip()) > 15]
        if not sentences:
            return LLMResponse(
                text="I do not have sufficient information to answer this question.",
                model=self.model_name,
            )

        scored = [
            (i, _tfidf_score(query_tokens, _tokenize(s)), s)
            for i, s in enumerate(sentences)
        ]
        scored.sort(key=lambda x: x[1], reverse=True)
        unique_q = set(query_tokens)
        min_hits = 1 if len(unique_q) <= 1 else min(2, len(unique_q))
        relevant = [
            s for s in scored[:3]
            if s[1] > 0 and len(unique_q & set(_tokenize(s[2]))) >= min_hits
        ]
        if not relevant:
            answer = "I do not have sufficient information to answer this question."
        else:
            top_indices = sorted([s[0] for s in relevant])
            answer = " ".join(sentences[i] for i in top_indices)

        return LLMResponse(
            text=answer,
            model=self.model_name,
            prompt_tokens=self._count_tokens(context + user_msg),
            completion_tokens=self._count_tokens(answer),
        )

    def stream(self, messages: List[Dict[str, str]], **kwargs) -> Iterator[str]:
        response = self.complete(messages, **kwargs)
        # Simulate streaming word by word
        for word in response.text.split(" "):
            yield word + " "
