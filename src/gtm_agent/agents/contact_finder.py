"""Contact discovery agent and runner."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from gtm_agent.agents.base import build_configured_agent, invoke_structured_agent
from gtm_agent.config.agents_config import get_agent_config
from gtm_agent.config.settings import Settings
from gtm_agent.guardrails import (
    SlidingWindowRateLimiter,
    sanitize_user_input,
    validate_contacts_output,
)
from gtm_agent.schemas import CompanyContactsList
from gtm_agent.tools.search import SearchClient, extract_domain


def _build_contact_search_queries(companies: list[dict[str, str]]) -> list[dict[str, Any]]:
    queries: list[dict[str, Any]] = []
    for comp in companies:
        name = comp.get("name", "").strip()
        if not name:
            continue
        queries.append(
            {
                "label": f"{name}:leadership",
                "query": (
                    f'"{name}" ("Founder" OR "Chief of Staff" OR "VP Sales" '
                    'OR "Head of GTM" OR "Partnerships" OR "Product Marketing")'
                ),
                "num_results": 6,
            }
        )
        domain = extract_domain(comp.get("website", ""))
        if domain:
            queries.append(
                {
                    "label": f"{name}:website_team",
                    "query": f"{name} leadership team founders about contact email",
                    "include_domains": [domain],
                    "num_results": 4,
                }
            )
    return queries


def contact_finder_agent(
    settings: Settings | None = None,
    search_client: SearchClient | None = None,
    llm_rate_limiter: SlidingWindowRateLimiter | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> Any:
    """Build the LangGraph-backed contact_finder_agent from centralized config."""
    return build_configured_agent(
        "contact_finder",
        response_format=CompanyContactsList,
        settings=settings,
        search_client=search_client,
        llm_rate_limiter=llm_rate_limiter,
        on_event=on_event,
    )


def run_contact_finder(
    agent: Any,
    companies: list[dict[str, str]],
    target_desc: str,
    offering_desc: str,
) -> list[dict[str, Any]]:
    """Find 2-3 decision-maker contacts (and verified or inferred emails) per company."""
    if not companies:
        return []

    cfg = get_agent_config("contact_finder")
    clean_target = sanitize_user_input(target_desc, field_name="target_desc", max_length=cfg.max_input_chars)
    clean_offering = sanitize_user_input(offering_desc, field_name="offering_desc", max_length=cfg.max_input_chars)

    prompt = cfg.user_prompt_template.format(
        target_desc=clean_target,
        offering_desc=clean_offering,
        companies_json=json.dumps(companies, ensure_ascii=False),
    )
    parsed = invoke_structured_agent(
        agent,
        prompt,
        schema_cls=CompanyContactsList,
        search_queries=_build_contact_search_queries(companies),
        recursion_limit=cfg.recursion_limit,
    )
    raw = [
        {"name": item.name, "contacts": [contact.model_dump() for contact in item.contacts]}
        for item in parsed.companies
    ]
    return validate_contacts_output(raw)
