"""LLM factory with Google Gemini primary and Groq automatic fallback."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from langchain.agents.middleware import AgentMiddleware, ModelFallbackMiddleware
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from pydantic import BaseModel

from gtm_agent.config.agents_config import AgentConfig
from gtm_agent.config.settings import Settings, get_settings
from gtm_agent.guardrails import SlidingWindowRateLimiter

logger = logging.getLogger("gtm_agent.llm")

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


def extract_json_or_raise(raw_text: str) -> dict[str, Any]:
    """Extract a JSON object from raw model output, handling fenced blocks, think tags, or prose."""
    text = raw_text.strip()
    if not text:
        raise ValueError("Model returned empty output; expected JSON object.")

    candidates: list[str] = [text]
    for match in _CODE_FENCE_RE.finditer(text):
        candidates.append(match.group(1).strip())

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    decoder = json.JSONDecoder()
    for idx, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            parsed, _ = decoder.raw_decode(text, idx)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue

    raise ValueError(f"Could not extract valid JSON object from response: {text[:200]!r}")


def content_to_text(content: Any) -> str:
    """Normalize LangChain message content (string or multimodal content block list) to text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict) and "text" in block:
                parts.append(str(block["text"]))
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts)
    return str(content)


class FallbackLoggerMiddleware(AgentMiddleware):
    """Log model failures before ModelFallbackMiddleware routes to the backup provider."""

    def wrap_model_call(
        self,
        request: Any,
        handler: Callable[[Any], Any],
    ) -> Any:
        try:
            return handler(request)
        except Exception as exc:
            logger.warning(
                "LLM call failed on %s (%s); triggering fallback if available.",
                type(request.model).__name__,
                exc,
            )
            raise

    async def awrap_model_call(
        self,
        request: Any,
        handler: Callable[[Any], Awaitable[Any]],
    ) -> Any:
        try:
            return await handler(request)
        except Exception as exc:
            logger.warning(
                "Async LLM call failed on %s (%s); triggering fallback if available.",
                type(request.model).__name__,
                exc,
            )
            raise


def build_gemini_llm(
    model: str,
    *,
    temperature: float,
    max_tokens: int | None,
    settings: Settings,
) -> ChatGoogleGenerativeAI:
    """Create a configured Google Gemini chat model."""
    return ChatGoogleGenerativeAI(
        model=model,
        google_api_key=settings.google_api_key,
        temperature=temperature,
        max_output_tokens=max_tokens,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def build_groq_llm(
    model: str,
    *,
    temperature: float,
    max_tokens: int | None,
    settings: Settings,
) -> ChatGroq:
    """Create a configured Groq chat model."""
    return ChatGroq(
        model=model,
        groq_api_key=settings.groq_api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        request_timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def resolve_agent_models(
    config: AgentConfig,
    settings: Settings | None = None,
) -> tuple[BaseChatModel, list[BaseChatModel]]:
    """Resolve primary (Gemini) and fallback (Groq) models for an agent config."""
    cfg = settings or get_settings()
    gemini_name = config.primary_model or cfg.gemini_model
    groq_name = config.fallback_model or cfg.groq_model

    has_gemini = bool(cfg.google_api_key)
    has_groq = bool(cfg.groq_api_key)

    if has_gemini and has_groq:
        primary = build_gemini_llm(
            gemini_name,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            settings=cfg,
        )
        fallback = build_groq_llm(
            groq_name,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            settings=cfg,
        )
        return primary, [fallback]

    if has_gemini:
        logger.warning(
            "GROQ_API_KEY not configured; %s will run on Gemini (%s) without Groq fallback.",
            config.name,
            gemini_name,
        )
        return (
            build_gemini_llm(
                gemini_name,
                temperature=config.temperature,
                max_tokens=config.max_tokens,
                settings=cfg,
            ),
            [],
        )

    if has_groq:
        logger.warning(
            "GOOGLE_API_KEY not configured; %s will run directly on Groq (%s).",
            config.name,
            groq_name,
        )
        return (
            build_groq_llm(
                groq_name,
                temperature=config.temperature,
                max_tokens=config.max_tokens,
                settings=cfg,
            ),
            [],
        )

    raise ValueError(
        "No LLM provider configured. Set GOOGLE_API_KEY and/or GROQ_API_KEY in your environment or .env."
    )


def build_fallback_middleware(fallbacks: list[BaseChatModel]) -> list[AgentMiddleware]:
    """Build LangChain middleware stack for observable primary->fallback execution."""
    if not fallbacks:
        return []
    return [ModelFallbackMiddleware(fallbacks[0], *fallbacks[1:]), FallbackLoggerMiddleware()]


def _single_model_structured_runnable(
    model: BaseChatModel,
    schema_cls: type[SchemaT],
    *,
    agent_name: str = "",
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> Runnable[Any, SchemaT]:
    """Bind Pydantic output schema cleanly without tool-calling conflicts."""
    if isinstance(model, ChatGoogleGenerativeAI):
        runnable: Runnable[Any, SchemaT] = model.with_structured_output(schema_cls)
    elif isinstance(model, ChatGroq):
        # Use json_mode + extract_json_or_raise so all Groq models (including Qwen) return valid Pydantic data.
        def _parse_groq(msg: Any) -> SchemaT:
            raw_text = content_to_text(getattr(msg, "content", msg))
            return schema_cls.model_validate(extract_json_or_raise(raw_text))

        runnable = model.bind(response_format={"type": "json_object"}) | RunnableLambda(_parse_groq)
    else:
        def _parse_generic(msg: Any) -> SchemaT:
            raw_text = content_to_text(getattr(msg, "content", msg))
            return schema_cls.model_validate(extract_json_or_raise(raw_text))

        runnable = model | RunnableLambda(_parse_generic)

    provider_name = type(model).__name__

    def _emit(payload: dict[str, Any]) -> None:
        if on_event is not None:
            try:
                on_event(payload)
            except Exception:
                pass

    def _logged_call(messages: Any) -> SchemaT:
        _emit(
            {
                "type": "log",
                "stage": "llm",
                "agent": agent_name,
                "provider": provider_name,
                "level": "info",
                "message": f"{agent_name or 'agent'} running structured synthesis via {provider_name}",
            }
        )
        try:
            return runnable.invoke(messages)
        except Exception as exc:
            logger.warning(
                "Structured LLM call failed on %s (%s); trying fallback if available.",
                provider_name,
                exc,
            )
            _emit(
                {
                    "type": "log",
                    "stage": "llm",
                    "agent": agent_name,
                    "provider": provider_name,
                    "level": "warn",
                    "message": f"{provider_name} failed ({str(exc)[:90]}); switching to fallback if configured",
                }
            )
            raise

    return RunnableLambda(_logged_call)


def build_structured_llm_with_fallback(
    config: AgentConfig,
    schema_cls: type[SchemaT],
    settings: Settings | None = None,
    *,
    rate_limiter: SlidingWindowRateLimiter | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> Runnable[Any, SchemaT]:
    """Build a tool-free Pydantic structured output chain with Gemini primary and Groq fallback."""
    cfg = settings or get_settings()
    limiter = rate_limiter or SlidingWindowRateLimiter(
        max_calls=cfg.llm_rate_limit_calls,
        window_seconds=cfg.llm_rate_limit_window_seconds,
        name="llm",
        max_wait_seconds=cfg.rate_limit_max_wait_seconds,
    )
    primary_model, fallback_models = resolve_agent_models(config, settings=cfg)
    primary_chain = _single_model_structured_runnable(
        primary_model,
        schema_cls,
        agent_name=config.name,
        on_event=on_event,
    )
    combined = (
        primary_chain
        if not fallback_models
        else primary_chain.with_fallbacks(
            [
                _single_model_structured_runnable(
                    fb,
                    schema_cls,
                    agent_name=config.name,
                    on_event=on_event,
                )
                for fb in fallback_models
            ]
        )
    )

    def _rate_limited_invoke(messages: Any) -> SchemaT:
        limiter.acquire()
        return combined.invoke(messages)

    return RunnableLambda(_rate_limited_invoke)
