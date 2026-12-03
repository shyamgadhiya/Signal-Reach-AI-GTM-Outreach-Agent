"""Runtime environment settings and logging setup."""

from __future__ import annotations

import logging
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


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

    # Guardrails & rate limiting (sliding window)
    search_rate_limit_calls: int = 30
    search_rate_limit_window_seconds: float = 60.0
    llm_rate_limit_calls: int = 20
    llm_rate_limit_window_seconds: float = 60.0
    api_rate_limit_calls: int = 15
    api_rate_limit_window_seconds: float = 60.0
    rate_limit_max_wait_seconds: float = 10.0

    # Frontend CORS origins (comma-separated JSON list in .env if customized)
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings loaded from environment / .env."""
    return Settings()


def configure_logging(level: str | None = None) -> None:
    """Configure consistent application logging once at startup."""
    resolved = (level or get_settings().log_level).upper()
    logging.basicConfig(
        level=getattr(logging, resolved, logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )
