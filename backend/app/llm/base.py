"""LLM provider interface."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Optional


@dataclass
class LLMResponse:
    text: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    raw: Optional[Dict[str, Any]] = None


class BaseLLM(ABC):
    @abstractmethod
    def complete(self, messages: List[Dict[str, str]], **kwargs) -> LLMResponse:
        """Synchronous completion."""

    def stream(self, messages: List[Dict[str, str]], **kwargs) -> Iterator[str]:
        """Streaming token iterator. Default: yield full response as one chunk."""
        response = self.complete(messages, **kwargs)
        yield response.text

    def _count_tokens(self, text: str) -> int:
        """Rough token estimate: 1 token ≈ 4 chars."""
        return max(1, len(text) // 4)
