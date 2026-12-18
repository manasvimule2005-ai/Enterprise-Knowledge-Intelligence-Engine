"""LLM factory: select provider based on config (auto-detects Gemini, OpenAI, Ollama, or Extractive)."""
from __future__ import annotations

from functools import lru_cache

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.llm.base import BaseLLM

log = get_logger(__name__)
settings = get_settings()

GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


def _ollama_reachable() -> bool:
    try:
        resp = httpx.get(f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags", timeout=1.0)
        return resp.status_code == 200
    except Exception:
        return False


@lru_cache(maxsize=1)
def get_llm() -> BaseLLM:
    provider = settings.LLM_PROVIDER.lower()
    log.info("llm_provider", provider=provider)

    if provider == "gemini" or (provider == "auto" and settings.GEMINI_API_KEY):
        from app.llm.openai_compat import OpenAICompatLLM

        return OpenAICompatLLM(
            base_url=GEMINI_OPENAI_BASE_URL,
            model=settings.GEMINI_MODEL,
            api_key=settings.GEMINI_API_KEY,
        )

    if provider == "openai_compat" or (provider == "auto" and settings.OPENAI_API_KEY):
        from app.llm.openai_compat import OpenAICompatLLM

        return OpenAICompatLLM()

    if provider == "ollama" or (provider == "auto" and _ollama_reachable()):
        from app.llm.ollama import OllamaLLM

        return OllamaLLM()

    # Fallback: offline extractive synthesizer
    from app.llm.extractive import ExtractiveLLM

    return ExtractiveLLM()
