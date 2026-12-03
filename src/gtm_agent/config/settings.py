"""Runtime environment settings and logging setup."""

from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from typing import Annotated, Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings for LLM and search providers."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM providers (Google Gemini primary, Groq fallback)
    google_api_key: str | None = None
    groq_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_model: str = "qwen/qwen3.8-27b"

    # Search providers (Exa primary, Tavily fallback)
    exa_api_key: str | None = None
    tavily_api_key: str | None = None

    # Shared runtime defaults
    llm_timeout_seconds: int = 60
    llm_max_retries: int = 2
    log_level: str = "INFO"

    # LangSmith tracing & evaluation
    langsmith_tracing: bool = False
    langsmith_api_key: str | None = None
    langsmith_project: str = "signalreach-gtm"
    langsmith_endpoint: str | None = None

    # Guardrails & rate limiting (sliding window)
    search_rate_limit_calls: int = 30
    search_rate_limit_window_seconds: float = 60.0
    llm_rate_limit_calls: int = 20
    llm_rate_limit_window_seconds: float = 60.0
    api_rate_limit_calls: int = 15
    api_rate_limit_window_seconds: float = 60.0
    rate_limit_max_wait_seconds: float = 10.0

    # Frontend CORS origins (supports JSON array or comma-separated string in Render/env)
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]
    cors_origin_regex: str | None = r"^https://.*\.vercel\.app$"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                items = json.loads(stripped)
            else:
                items = stripped.split(",")
            return [str(item).strip().rstrip("/") for item in items if str(item).strip()]
        if isinstance(value, (list, tuple)):
            return [str(item).strip().rstrip("/") for item in value if str(item).strip()]
        return list(value)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings loaded from environment / .env."""
    return Settings()


def configure_langsmith(settings: Settings | None = None) -> bool:
    """Sync LangSmith settings from .env/Settings into process env so LangChain traces automatically."""
    cfg = settings or get_settings()
    if not cfg.langsmith_tracing:
        return False
    if not cfg.langsmith_api_key:
        logging.getLogger("gtm_agent.settings").warning(
            "LANGSMITH_TRACING=true but LANGSMITH_API_KEY is unset; tracing disabled."
        )
        return False

    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = cfg.langsmith_api_key
    os.environ["LANGSMITH_PROJECT"] = cfg.langsmith_project
    if cfg.langsmith_endpoint:
        os.environ["LANGSMITH_ENDPOINT"] = cfg.langsmith_endpoint
    return True


def configure_logging(level: str | None = None) -> None:
    """Configure consistent application logging once at startup."""
    resolved = (level or get_settings().log_level).upper()
    logging.basicConfig(
        level=getattr(logging, resolved, logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )
