"""Website + Reddit research agent and runner."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from gtm_agent.agents.base import build_configured_agent, invoke_structured_agent
from gtm_agent.config.agents_config import get_agent_config
from gtm_agent.config.settings import Settings
from gtm_agent.guardrails import SlidingWindowRateLimiter, validate_research_output
from gtm_agent.schemas import CompanyResearchList
from gtm_agent.tools.search import SearchClient, extract_domain


def _build_research_search_queries(companies: list[dict[str, str]]) -> list[dict[str, Any]]:
    queries: list[dict[str, Any]] = []
    for comp in companies:
        name = comp.get("name", "").strip()
        if not name:
            continue
        domain = extract_domain(comp.get("website", ""))
        if domain:
            queries.append(
                {
                    "label": f"{name}:website",
                    "query": f"{name} product pricing customers announcement",
                    "include_domains": [domain],
                    "num_results": 4,
                }
            )
        queries.append(
            {
                "label": f"{name}:reddit",
                "query": f"{name} review OR feedback OR pricing OR alternatives",
                "include_domains": ["reddit.com"],
                "num_results": 5,
            }
        )
    return queries


def research_agent(
    settings: Settings | None = None,
    search_client: SearchClient | None = None,
    llm_rate_limiter: SlidingWindowRateLimiter | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> Any:
    """Build the LangGraph-backed research_agent from centralized config."""
    return build_configured_agent(
        "research",
        response_format=CompanyResearchList,
        settings=settings,
        search_client=search_client,
        llm_rate_limiter=llm_rate_limiter,
        on_event=on_event,
    )


def run_research(
    agent: Any,
    companies: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """Gather 2-4 personalization insights per company from website and Reddit."""
    if not companies:
        return []

    cfg = get_agent_config("research")
    prompt = cfg.user_prompt_template.format(
        companies_json=json.dumps(companies, ensure_ascii=False),
    )
    parsed = invoke_structured_agent(
        agent,
        prompt,
        schema_cls=CompanyResearchList,
        search_queries=_build_research_search_queries(companies),
        recursion_limit=cfg.recursion_limit,
    )
    raw = [{"name": item.name, "insights": item.insights} for item in parsed.companies]
    return validate_research_output(raw)
