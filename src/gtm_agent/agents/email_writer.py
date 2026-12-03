"""Tailored outbound email writer agent and runner."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from gtm_agent.agents.base import build_configured_agent, invoke_structured_agent
from gtm_agent.config.agents_config import get_agent_config, resolve_email_style_instructions
from gtm_agent.config.settings import Settings, get_settings
from gtm_agent.guardrails import (
    SlidingWindowRateLimiter,
    sanitize_user_input,
    validate_email_drafts_output,
)
from gtm_agent.schemas import EmailDraftList


def email_writer_agent(
    settings: Settings | None = None,
    llm_rate_limiter: SlidingWindowRateLimiter | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> Any:
    """Build the LangGraph-backed email_writer_agent from centralized config."""
    return build_configured_agent(
        "email_writer",
        response_format=EmailDraftList,
        settings=settings,
        llm_rate_limiter=llm_rate_limiter,
        on_event=on_event,
    )


def run_email_writer(
    agent: Any,
    companies: list[dict[str, str]],
    contacts: list[dict[str, Any]],
    research: list[dict[str, Any]],
    offering_desc: str,
    email_style: str = "professional",
    sender_context: str = "",
    *,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Draft personalized outreach emails for discovered contacts in the chosen style."""
    has_any_contact = any(entry.get("contacts") for entry in contacts)
    if not companies or not has_any_contact:
        return []

    cfg = get_agent_config("email_writer")
    clean_offering = sanitize_user_input(offering_desc, field_name="offering_desc", max_length=cfg.max_input_chars)
    clean_style = sanitize_user_input(email_style, field_name="email_style", max_length=300)
    clean_sender = sanitize_user_input(
        sender_context,
        field_name="sender_context",
        max_length=500,
        allow_empty=True,
    )

    prompt = cfg.user_prompt_template.format(
        email_style=clean_style,
        style_instructions=resolve_email_style_instructions(clean_style),
        offering_desc=clean_offering,
        sender_context=clean_sender or "Not specified; keep sign-off placeholder clean.",
        companies_json=json.dumps(companies, ensure_ascii=False),
        contacts_json=json.dumps(contacts, ensure_ascii=False),
        research_json=json.dumps(research, ensure_ascii=False),
    )
    parsed = invoke_structured_agent(
        agent,
        prompt,
        schema_cls=EmailDraftList,
        recursion_limit=cfg.recursion_limit,
    )
    runtime_settings = settings or get_settings()
    return validate_email_drafts_output(
        [draft.model_dump() for draft in parsed.emails],
        secrets=(
            runtime_settings.google_api_key,
            runtime_settings.groq_api_key,
            runtime_settings.exa_api_key,
            runtime_settings.tavily_api_key,
        ),
    )
