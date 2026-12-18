"""Ollama LLM provider."""
from __future__ import annotations

import json
from typing import Dict, Iterator, List

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.llm.base import BaseLLM, LLMResponse

log = get_logger(__name__)
settings = get_settings()


class OllamaLLM(BaseLLM):
    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL

    def complete(self, messages: List[Dict[str, str]], **kwargs) -> LLMResponse:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": kwargs.get("temperature", settings.LLM_TEMPERATURE),
                "num_predict": kwargs.get("max_tokens", settings.LLM_MAX_TOKENS),
            },
        }
        try:
            resp = httpx.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=120,
            )
            resp.raise_for_status()
            data = resp.json()
            text = data.get("message", {}).get("content", "")
            return LLMResponse(
                text=text,
                model=self.model,
                prompt_tokens=data.get("prompt_eval_count", self._count_tokens(str(messages))),
                completion_tokens=data.get("eval_count", self._count_tokens(text)),
                raw=data,
            )
        except Exception as exc:
            log.warning("ollama_failed", error=str(exc))
            raise

    def stream(self, messages: List[Dict[str, str]], **kwargs) -> Iterator[str]:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "options": {
                "temperature": kwargs.get("temperature", settings.LLM_TEMPERATURE),
                "num_predict": kwargs.get("max_tokens", settings.LLM_MAX_TOKENS),
            },
        }
        try:
            with httpx.stream(
                "POST",
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=120,
            ) as resp:
                for line in resp.iter_lines():
                    if line:
                        try:
                            data = json.loads(line)
                            token = data.get("message", {}).get("content", "")
                            if token:
                                yield token
                        except json.JSONDecodeError:
                            pass
        except Exception as exc:
            log.warning("ollama_stream_failed", error=str(exc))
            yield "[Error: LLM unavailable. Using extractive fallback.]"
