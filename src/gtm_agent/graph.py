"""LangGraph orchestration for the 4-agent B2B outreach pipeline."""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

from langgraph.graph import END, START, StateGraph

from gtm_agent.agents import (
    company_finder_agent,
    contact_finder_agent,
    email_writer_agent,
    research_agent,
    run_company_finder,
    run_contact_finder,
    run_email_writer,
    run_research,
)
from gtm_agent.config.settings import Settings, get_settings
from gtm_agent.guardrails import (
    InputGuardrailError,
    RateLimitExceededError,
    SlidingWindowRateLimiter,
)
from gtm_agent.schemas import OutreachState
from gtm_agent.tools.search import SearchClient

logger = logging.getLogger("gtm_agent.graph")
EventCallback = Callable[[dict[str, Any]], None]


def _route_after_company_discovery(state: OutreachState) -> list[str] | str:
    if state.get("companies"):
        return ["contact_finder", "research"]
    logger.warning("No companies discovered; ending workflow early.")
    return END


def build_outreach_graph(
    *,
    settings: Settings | None = None,
    search_client: SearchClient | None = None,
    llm_rate_limiter: SlidingWindowRateLimiter | None = None,
    on_event: EventCallback | None = None,
    company_agent: Any = None,
    contact_agent: Any = None,
    res_agent: Any = None,
    writer_agent: Any = None,
) -> Any:
    """Compile the LangGraph StateGraph with parallel contact discovery & research."""
    cfg = settings or get_settings()
    shared_search = search_client or SearchClient(settings=cfg, on_event=on_event)
    shared_llm_limiter = llm_rate_limiter or SlidingWindowRateLimiter(
        max_calls=cfg.llm_rate_limit_calls,
        window_seconds=cfg.llm_rate_limit_window_seconds,
        name="llm",
        max_wait_seconds=cfg.rate_limit_max_wait_seconds,
    )
    c_finder = company_agent or company_finder_agent(
        settings=cfg,
        search_client=shared_search,
        llm_rate_limiter=shared_llm_limiter,
        on_event=on_event,
    )
    p_finder = contact_agent or contact_finder_agent(
        settings=cfg,
        search_client=shared_search,
        llm_rate_limiter=shared_llm_limiter,
        on_event=on_event,
    )
    researcher = res_agent or research_agent(
        settings=cfg,
        search_client=shared_search,
        llm_rate_limiter=shared_llm_limiter,
        on_event=on_event,
    )
    writer = writer_agent or email_writer_agent(
        settings=cfg,
        llm_rate_limiter=shared_llm_limiter,
        on_event=on_event,
    )

    progress_lock = threading.Lock()
    parallel_done = 0

    def emit(payload: dict[str, Any]) -> None:
        if on_event is not None:
            try:
                on_event({"ts": time.time(), **payload})
            except Exception:
                pass

    def company_finder_node(state: OutreachState) -> dict[str, Any]:
        logger.info("Running company_finder_agent (max_companies=%s)...", state["max_companies"])
        emit(
            {
                "type": "agent_started",
                "agent": "company_finder",
                "progress": 12,
                "message": f"Discovering up to {state['max_companies']} B2B target accounts...",
            }
        )
        try:
            companies = run_company_finder(
                c_finder,
                target_desc=state["target_desc"],
                offering_desc=state["offering_desc"],
                max_companies=state["max_companies"],
            )
            emit(
                {
                    "type": "agent_completed",
                    "agent": "company_finder",
                    "progress": 32 if companies else 100,
                    "message": f"Discovered {len(companies)} target accounts",
                    "data": {"companies": companies},
                }
            )
            return {"companies": companies}
        except (InputGuardrailError, RateLimitExceededError):
            raise
        except Exception as exc:
            logger.exception("company_finder_agent failed.")
            emit(
                {
                    "type": "agent_failed",
                    "agent": "company_finder",
                    "progress": 32,
                    "message": f"company_finder failed: {exc}",
                }
            )
            return {"companies": [], "errors": [f"company_finder failed: {exc}"]}

    def contact_finder_node(state: OutreachState) -> dict[str, Any]:
        nonlocal parallel_done
        logger.info("Running contact_finder_agent for %d companies...", len(state["companies"]))
        emit(
            {
                "type": "agent_started",
                "agent": "contact_finder",
                "progress": 40,
                "message": f"Finding decision makers across {len(state['companies'])} accounts...",
            }
        )
        try:
            contacts = run_contact_finder(
                p_finder,
                companies=state["companies"],
                target_desc=state["target_desc"],
                offering_desc=state["offering_desc"],
            )
            total_contacts = sum(len(item.get("contacts", [])) for item in contacts)
            with progress_lock:
                parallel_done += 1
                pct = 58 if parallel_done == 1 else 76
            emit(
                {
                    "type": "agent_completed",
                    "agent": "contact_finder",
                    "progress": pct,
                    "message": f"Identified {total_contacts} decision makers",
                    "data": {"contacts_by_company": contacts},
                }
            )
            return {"contacts_by_company": contacts}
        except (InputGuardrailError, RateLimitExceededError):
            raise
        except Exception as exc:
            logger.exception("contact_finder_agent failed.")
            emit(
                {
                    "type": "agent_failed",
                    "agent": "contact_finder",
                    "message": f"contact_finder failed: {exc}",
                }
            )
            return {"contacts_by_company": [], "errors": [f"contact_finder failed: {exc}"]}

    def research_node(state: OutreachState) -> dict[str, Any]:
        nonlocal parallel_done
        logger.info("Running research_agent for %d companies...", len(state["companies"]))
        emit(
            {
                "type": "agent_started",
                "agent": "research",
                "progress": 40,
                "message": f"Gathering website & Reddit signals for {len(state['companies'])} accounts...",
            }
        )
        try:
            research = run_research(
                researcher,
                companies=state["companies"],
            )
            total_insights = sum(len(item.get("insights", [])) for item in research)
            with progress_lock:
                parallel_done += 1
                pct = 58 if parallel_done == 1 else 76
            emit(
                {
                    "type": "agent_completed",
                    "agent": "research",
                    "progress": pct,
                    "message": f"Collected {total_insights} website & Reddit signals",
                    "data": {"research_by_company": research},
                }
            )
            return {"research_by_company": research}
        except (InputGuardrailError, RateLimitExceededError):
            raise
        except Exception as exc:
            logger.exception("research_agent failed.")
            emit(
                {
                    "type": "agent_failed",
                    "agent": "research",
                    "message": f"research failed: {exc}",
                }
            )
            return {"research_by_company": [], "errors": [f"research failed: {exc}"]}

    def email_writer_node(state: OutreachState) -> dict[str, Any]:
        contacts = state.get("contacts_by_company", [])
        if not any(item.get("contacts") for item in contacts):
            logger.warning("No contacts found; skipping email_writer_agent.")
            emit(
                {
                    "type": "agent_completed",
                    "agent": "email_writer",
                    "progress": 96,
                    "message": "Skipped email drafting (no contacts found)",
                    "data": {"emails": []},
                }
            )
            return {"emails": []}

        logger.info("Running email_writer_agent in style '%s'...", state["email_style"])
        emit(
            {
                "type": "agent_started",
                "agent": "email_writer",
                "progress": 82,
                "message": f"Drafting personalized outreach emails ({state['email_style']} style)...",
            }
        )
        try:
            emails = run_email_writer(
                writer,
                companies=state["companies"],
                contacts=contacts,
                research=state.get("research_by_company", []),
                offering_desc=state["offering_desc"],
                email_style=state["email_style"],
                sender_context=state.get("sender_context", ""),
                settings=cfg,
            )
            emit(
                {
                    "type": "agent_completed",
                    "agent": "email_writer",
                    "progress": 96,
                    "message": f"Generated {len(emails)} tailored outreach drafts",
                    "data": {"emails": emails},
                }
            )
            return {"emails": emails}
        except (InputGuardrailError, RateLimitExceededError):
            raise
        except Exception as exc:
            logger.exception("email_writer_agent failed.")
            emit(
                {
                    "type": "agent_failed",
                    "agent": "email_writer",
                    "message": f"email_writer failed: {exc}",
                }
            )
            return {"emails": [], "errors": [f"email_writer failed: {exc}"]}

    builder = StateGraph(OutreachState)
    builder.add_node("company_finder", company_finder_node)
    builder.add_node("contact_finder", contact_finder_node)
    builder.add_node("research", research_node)
    builder.add_node("email_writer", email_writer_node)

    builder.add_edge(START, "company_finder")
    builder.add_conditional_edges(
        "company_finder",
        _route_after_company_discovery,
        ["contact_finder", "research", END],
    )
    builder.add_edge(["contact_finder", "research"], "email_writer")
    builder.add_edge("email_writer", END)

    return builder.compile()


def run_outreach_pipeline(
    *,
    target_desc: str,
    offering_desc: str,
    max_companies: int = 3,
    email_style: str = "professional",
    sender_context: str = "",
    settings: Settings | None = None,
    graph: Any = None,
) -> dict[str, Any]:
    """Execute the full B2B outreach multi-agent graph and return final state."""
    compiled = graph or build_outreach_graph(settings=settings)
    initial_state: OutreachState = {
        "target_desc": target_desc,
        "offering_desc": offering_desc,
        "max_companies": max(1, min(max_companies, 10)),
        "email_style": email_style,
        "sender_context": sender_context,
        "companies": [],
        "contacts_by_company": [],
        "research_by_company": [],
        "emails": [],
        "errors": [],
    }
    return compiled.invoke(initial_state)


def stream_outreach_pipeline(
    *,
    target_desc: str,
    offering_desc: str,
    max_companies: int = 3,
    email_style: str = "professional",
    sender_context: str = "",
    settings: Settings | None = None,
    search_rate_limiter: SlidingWindowRateLimiter | None = None,
    llm_rate_limiter: SlidingWindowRateLimiter | None = None,
    graph: Any = None,
    company_agent: Any = None,
    contact_agent: Any = None,
    res_agent: Any = None,
    writer_agent: Any = None,
) -> Iterator[dict[str, Any]]:
    """Run the LangGraph pipeline in a background worker and yield live progress events."""
    cfg = settings or get_settings()
    event_queue: queue.Queue[dict[str, Any] | None] = queue.Queue()

    def _push(event: dict[str, Any]) -> None:
        event_queue.put({"ts": time.time(), **event})

    compiled = graph or build_outreach_graph(
        settings=cfg,
        search_client=SearchClient(
            settings=cfg,
            rate_limiter=search_rate_limiter,
            on_event=_push,
        ),
        llm_rate_limiter=llm_rate_limiter,
        on_event=_push,
        company_agent=company_agent,
        contact_agent=contact_agent,
        res_agent=res_agent,
        writer_agent=writer_agent,
    )

    def _worker() -> None:
        _push(
            {
                "type": "pipeline_started",
                "progress": 5,
                "message": "Initialized 4-agent LangGraph outreach pipeline",
            }
        )
        try:
            result = run_outreach_pipeline(
                target_desc=target_desc,
                offering_desc=offering_desc,
                max_companies=max_companies,
                email_style=email_style,
                sender_context=sender_context,
                settings=cfg,
                graph=compiled,
            )
            _push(
                {
                    "type": "pipeline_completed",
                    "progress": 100,
                    "message": f"Workflow complete — {len(result.get('emails', []))} drafts ready",
                    "data": result,
                }
            )
        except Exception as exc:
            logger.exception("Streaming outreach pipeline failed.")
            status = 500
            if isinstance(exc, InputGuardrailError):
                status = 400
            elif isinstance(exc, RateLimitExceededError):
                status = 429
            elif isinstance(exc, ValueError):
                status = 503
            _push(
                {
                    "type": "pipeline_error",
                    "progress": 100,
                    "status": status,
                    "detail": str(exc),
                }
            )
        finally:
            event_queue.put(None)

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()

    while True:
        try:
            item = event_queue.get(timeout=15.0)
        except queue.Empty:
            yield {"type": "heartbeat", "ts": time.time()}
            continue
        if item is None:
            break
        yield item
