"""OpenAI-compatible LLM provider (also works with Together, Groq, etc.)."""
from __future__ import annotations

from typing import Dict, Iterator, List

from app.core.config import get_settings
from app.core.logging import get_logger
from app.llm.base import BaseLLM, LLMResponse

log = get_logger(__name__)
settings = get_settings()


class OpenAICompatLLM(BaseLLM):
    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self.base_url = base_url or settings.OPENAI_COMPAT_BASE_URL
        self.model = model or settings.OPENAI_COMPAT_MODEL or "gpt-3.5-turbo"
        self.api_key = api_key or settings.OPENAI_API_KEY or "none"

    def _client(self):
        try:
            from openai import OpenAI

            return OpenAI(base_url=self.base_url, api_key=self.api_key)
        except ImportError:
            raise RuntimeError("pip install openai to use OpenAI-compatible provider")

    def complete(self, messages: List[Dict[str, str]], **kwargs) -> LLMResponse:
        client = self._client()
        resp = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=kwargs.get("temperature", settings.LLM_TEMPERATURE),
            max_tokens=kwargs.get("max_tokens", settings.LLM_MAX_TOKENS),
        )
        text = resp.choices[0].message.content or ""
        return LLMResponse(
            text=text,
            model=self.model,
            prompt_tokens=getattr(resp.usage, "prompt_tokens", 0),
            completion_tokens=getattr(resp.usage, "completion_tokens", 0),
        )

    def stream(self, messages: List[Dict[str, str]], **kwargs) -> Iterator[str]:
        client = self._client()
        with client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=kwargs.get("temperature", settings.LLM_TEMPERATURE),
            max_tokens=kwargs.get("max_tokens", settings.LLM_MAX_TOKENS),
            stream=True,
        ) as stream:
            for chunk in stream:
                token = chunk.choices[0].delta.content or ""
                if token:
                    yield token
