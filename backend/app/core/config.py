"""Application configuration via environment variables."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
_DEFAULT_SQLITE_URL = f"sqlite:///{(_BACKEND_DIR / 'eke.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    APP_NAME: str = "Enterprise Knowledge Intelligence Engine"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    SECRET_KEY: str = Field(default="change-me-in-production-32-chars!!")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 8

    # Database
    DATABASE_URL: str = _DEFAULT_SQLITE_URL

    # Vector DB
    QDRANT_URL: Optional[str] = None  # e.g. http://localhost:6333
    QDRANT_PATH: str = str((_BACKEND_DIR / "qdrant_data").as_posix())
    QDRANT_COLLECTION: str = "knowledge"
    USE_IN_MEMORY_VECTOR: bool = False  # use persistent local Qdrant by default

    # Embedding
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    EMBEDDING_DEVICE: str = "cpu"
    EMBEDDING_BATCH_SIZE: int = 32

    # Reranker
    RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    RERANKER_TOP_K: int = 5
    RETRIEVAL_TOP_K: int = 20  # pre-rerank pool

    # NLI grounding
    NLI_MODEL: str = "cross-encoder/nli-deberta-v3-small"
    FAITHFULNESS_THRESHOLD: float = 0.5

    # LLM
    LLM_PROVIDER: str = "auto"  # auto | ollama | openai_compat | gemini | extractive
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    OPENAI_COMPAT_BASE_URL: Optional[str] = None
    OPENAI_COMPAT_MODEL: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.5-flash"
    LLM_MAX_TOKENS: int = 1024
    LLM_TEMPERATURE: float = 0.1

    # Chunking
    CHUNK_SIZE: int = 512
    CHUNK_OVERLAP: int = 64
    MIN_CHUNK_SIZE: int = 50

    # Upload
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 50
    ALLOWED_EXTENSIONS: List[str] = ["pdf", "docx", "txt", "md", "html"]

    # Rate limiting
    RATE_LIMIT_PER_MINUTE: int = 60

    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://localhost:3000"]

    # Semantic cache
    CACHE_SIMILARITY_THRESHOLD: float = 0.92
    CACHE_MAX_SIZE: int = 1000

    # Prometheus
    PROMETHEUS_ENABLED: bool = True

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_db(cls, v: str) -> str:
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
