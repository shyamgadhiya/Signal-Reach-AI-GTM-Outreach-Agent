"""Company discovery agent and runner."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from gtm_agent.agents.base import build_configured_agent, invoke_structured_agent
from gtm_agent.config.agents_config import get_agent_config
from gtm_agent.config.settings import Settings
from gtm_agent.guardrails import (
    SlidingWindowRateLimiter,
    sanitize_user_input,
    validate_companies_output,
)
from gtm_agent.schemas import CompanyList
from gtm_agent.tools.search import SearchClient

_PLACEHOLDER_OFFERINGS = {"string", "none", "n/a", "na", "test", ""}


def _build_company_search_queries(
    target_desc: str,
    offering_desc: str,
    max_companies: int,
) -> list[dict[str, Any]]:
    num_results = max(6, min(max_companies * 3, 10))
    queries: list[dict[str, Any]] = [
        {"label": "company_discovery", "query": f"{target_desc} companies startups", "num_results": num_results},
        {"label": "b2b_accounts", "query": f"top B2B {target_desc} companies", "num_results": num_results},
    ]
    clean_offering = offering_desc.strip()
    if clean_offering.lower() not in _PLACEHOLDER_OFFERINGS and len(clean_offering) >= 4:
        queries.append(
            {
                "label": "offering_fit",
                "query": f"{target_desc} companies needing {clean_offering[:120]}",
                "num_results": min(num_results, 8),
            }
        )
    return queries


def company_finder_agent(
    settings: Settings | None = None,
    search_client: SearchClient | None = None,
    llm_rate_limiter: SlidingWindowRateLimiter | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> Any:
    """Build the LangGraph-backed company_finder_agent from centralized config."""
    return build_configured_agent(
        "company_finder",
        response_format=CompanyList,
        settings=settings,
        search_client=search_client,
        llm_rate_limiter=llm_rate_limiter,
        on_event=on_event,
    )


def run_company_finder(
    agent: Any,
    target_desc: str,
    offering_desc: str,
    max_companies: int,
) -> list[dict[str, str]]:
    """Discover up to max_companies (clamped 1..10) high-fit B2B accounts."""
    bounded = max(1, min(max_companies, 10))
    cfg = get_agent_config("company_finder")
    clean_target = sanitize_user_input(target_desc, field_name="target_desc", max_length=cfg.max_input_chars)
    clean_offering = sanitize_user_input(offering_desc, field_name="offering_desc", max_length=cfg.max_input_chars)

    prompt = cfg.user_prompt_template.format(
        max_companies=bounded,
        target_desc=clean_target,
        offering_desc=clean_offering,
    )
    parsed = invoke_structured_agent(
        agent,
        prompt,
        schema_cls=CompanyList,
        search_queries=_build_company_search_queries(clean_target, clean_offering, bounded),
        recursion_limit=cfg.recursion_limit,
    )
    raw_companies = [company.model_dump() for company in parsed.companies]
    return validate_companies_output(raw_companies, max_companies=bounded)
