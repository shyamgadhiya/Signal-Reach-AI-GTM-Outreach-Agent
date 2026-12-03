"""Shared LangGraph agent builder, invocation helper, and JSON extraction utilities."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypedDict, TypeVar

from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from gtm_agent.config.agents_config import get_agent_config
from gtm_agent.config.settings import Settings
from gtm_agent.guardrails import SlidingWindowRateLimiter, cap_search_context
from gtm_agent.llm import (
    build_structured_llm_with_fallback,
    content_to_text,
    extract_json_or_raise,
)
from gtm_agent.tools.search import SearchClient

logger = logging.getLogger("gtm_agent.agents")
SchemaT = TypeVar("SchemaT", bound=BaseModel)


class AgentGraphState(TypedDict, total=False):
    """Internal LangGraph state shared inside each specialized agent."""

    messages: list[Any]
    search_queries: list[dict[str, Any]]
    search_context: str
    structured_response: Any


def _extract_last_message_text(result: Any) -> str:
    """Read text content safely from LangChain message outputs (including Gemini block lists)."""
    if isinstance(result, str):
        return result
    if not isinstance(result, dict):
        return content_to_text(getattr(result, "content", result))

    messages = result.get("messages") or []
    if not messages:
        return json.dumps(result, ensure_ascii=False)
    last = messages[-1]
    content = last.get("content", "") if isinstance(last, dict) else getattr(last, "content", "")
    return content_to_text(content)


def build_configured_agent(
    config_key: str,
    *,
    response_format: type[BaseModel],
    settings: Settings | None = None,
    search_client: SearchClient | None = None,
    llm_rate_limiter: SlidingWindowRateLimiter | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> Any:
    """Build a compiled LangGraph agent from agents_config.py.

    Agents with search tools run deterministic Exa->Tavily grounding before a
    tool-free Pydantic extraction call (Gemini primary -> Groq fallback), avoiding
    provider tool-calling/json-mode conflicts across open-weight fallback models.
    """
    cfg = get_agent_config(config_key)
    structured_llm = build_structured_llm_with_fallback(
        cfg,
        response_format,
        settings=settings,
        rate_limiter=llm_rate_limiter,
        on_event=on_event,
    )
    client = search_client or SearchClient(settings=settings, on_event=on_event)

    def search_node(state: AgentGraphState) -> dict[str, Any]:
        queries = list(state.get("search_queries") or [])
        if not queries:
            fallback_query = _extract_last_message_text(state)[:250]
            queries = [{"label": "web", "query": fallback_query, "include_domains": None, "num_results": 5}]

        if len(queries) > cfg.max_tool_calls:
            logger.warning(
                "%s capped search tool calls from %d to max_tool_calls=%d.",
                cfg.name,
                len(queries),
                cfg.max_tool_calls,
            )
            queries = queries[: cfg.max_tool_calls]

        def _run_one(item: dict[str, Any]) -> dict[str, Any]:
            hit = client.search(
                item["query"],
                num_results=item.get("num_results", 5),
                include_domains=item.get("include_domains"),
            )
            return {"label": item.get("label", "web"), **hit}

        if len(queries) == 1:
            results = [_run_one(queries[0])]
        else:
            with ThreadPoolExecutor(max_workers=min(4, len(queries))) as pool:
                results = list(pool.map(_run_one, queries))

        return {"search_context": cap_search_context(results, max_chars=cfg.max_context_chars)}

    def synthesize_node(state: AgentGraphState) -> dict[str, Any]:
        user_prompt = _extract_last_message_text(state)
        search_context = state.get("search_context")
        if search_context:
            full_prompt = (
                f"{user_prompt}\n\n"
                "Use ONLY the grounded search results below (alongside known domain patterns "
                "when inferring emails with inferred=true). Return valid JSON matching the schema.\n"
                f"Grounded Search Results JSON:\n{search_context}"
            )
        else:
            full_prompt = f"{user_prompt}\n\nReturn valid JSON matching the schema."

        parsed = structured_llm.invoke(
            [
                ("system", cfg.system_prompt),
                ("human", full_prompt),
            ]
        )
        return {
            "messages": [AIMessage(content=parsed.model_dump_json())],
            "structured_response": parsed,
        }

    builder = StateGraph(AgentGraphState)
    builder.add_node("synthesize", synthesize_node)

    if cfg.tool_names:
        builder.add_node("search", search_node)
        builder.add_edge(START, "search")
        builder.add_edge("search", "synthesize")
    else:
        builder.add_edge(START, "synthesize")

    builder.add_edge("synthesize", END)
    return builder.compile(name=cfg.name)


def invoke_structured_agent(
    agent: Any,
    prompt: str,
    *,
    schema_cls: type[SchemaT],
    search_queries: list[dict[str, Any]] | None = None,
    recursion_limit: int = 20,
) -> SchemaT:
    """Run a compiled agent and return a validated Pydantic model (with JSON fallback)."""
    payload: dict[str, Any] = {"messages": [{"role": "user", "content": prompt}]}
    if search_queries:
        payload["search_queries"] = search_queries

    result = agent.invoke(
        payload,
        config={"recursion_limit": recursion_limit},
    )

    if isinstance(result, dict) and result.get("structured_response") is not None:
        structured = result["structured_response"]
        if isinstance(structured, schema_cls):
            return structured
        return schema_cls.model_validate(structured)

    raw_text = _extract_last_message_text(result)
    parsed = extract_json_or_raise(raw_text)
    return schema_cls.model_validate(parsed)
