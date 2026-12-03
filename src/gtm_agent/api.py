"""FastAPI backend exposing the LangGraph B2B outreach pipeline and individual agents."""

from __future__ import annotations

import json
import logging
import math
import threading
from collections.abc import Callable, Iterator
from typing import Any, TypeVar

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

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
from gtm_agent.config.agents_config import (
    AGENT_CONFIGS,
    EMAIL_STYLES,
    TARGET_CONTACT_PERSONAS,
    get_agent_config,
)
from gtm_agent.config.settings import Settings, configure_langsmith, configure_logging, get_settings
from gtm_agent.graph import build_outreach_graph, run_outreach_pipeline, stream_outreach_pipeline
from gtm_agent.guardrails import (
    InputGuardrailError,
    RateLimitExceededError,
    SlidingWindowRateLimiter,
    sanitize_user_input,
)
from gtm_agent.llm import resolve_agent_models
from gtm_agent.schemas import (
    AgentSummary,
    CompanyContactsList,
    CompanyFinderRequest,
    CompanyList,
    CompanyResearchList,
    ContactFinderRequest,
    EmailDraftList,
    EmailWriterRequest,
    HealthResponse,
    OptionsResponse,
    OutreachRunRequest,
    OutreachRunResponse,
    ResearchRequest,
)
from gtm_agent.tools.search import SearchClient

logger = logging.getLogger("gtm_agent.api")
T = TypeVar("T")


class _RuntimeContainer:
    """Thread-safe lazy container so /health and /docs load even before API keys are configured."""

    def __init__(
        self,
        *,
        settings: Settings,
        search_client: SearchClient | None = None,
        graph: Any = None,
        company_agent: Any = None,
        contact_agent: Any = None,
        res_agent: Any = None,
        writer_agent: Any = None,
    ) -> None:
        self.settings = settings
        self.search_client = search_client or SearchClient(settings=settings)
        self.llm_rate_limiter = SlidingWindowRateLimiter(
            max_calls=settings.llm_rate_limit_calls,
            window_seconds=settings.llm_rate_limit_window_seconds,
            name="llm",
            max_wait_seconds=settings.rate_limit_max_wait_seconds,
        )
        self.graph = graph
        self.company_agent = company_agent
        self.contact_agent = contact_agent
        self.res_agent = res_agent
        self.writer_agent = writer_agent
        self._lock = threading.Lock()

    def get_company_agent(self) -> Any:
        with self._lock:
            if self.company_agent is None:
                self.company_agent = company_finder_agent(
                    settings=self.settings,
                    search_client=self.search_client,
                    llm_rate_limiter=self.llm_rate_limiter,
                )
            return self.company_agent

    def get_contact_agent(self) -> Any:
        with self._lock:
            if self.contact_agent is None:
                self.contact_agent = contact_finder_agent(
                    settings=self.settings,
                    search_client=self.search_client,
                    llm_rate_limiter=self.llm_rate_limiter,
                )
            return self.contact_agent

    def get_research_agent(self) -> Any:
        with self._lock:
            if self.res_agent is None:
                self.res_agent = research_agent(
                    settings=self.settings,
                    search_client=self.search_client,
                    llm_rate_limiter=self.llm_rate_limiter,
                )
            return self.res_agent

    def get_writer_agent(self) -> Any:
        with self._lock:
            if self.writer_agent is None:
                self.writer_agent = email_writer_agent(
                    settings=self.settings,
                    llm_rate_limiter=self.llm_rate_limiter,
                )
            return self.writer_agent

    def get_graph(self) -> Any:
        with self._lock:
            if self.graph is None:
                self.graph = build_outreach_graph(
                    settings=self.settings,
                    search_client=self.search_client,
                    llm_rate_limiter=self.llm_rate_limiter,
                    company_agent=self.company_agent,
                    contact_agent=self.contact_agent,
                    res_agent=self.res_agent,
                    writer_agent=self.writer_agent,
                )
            return self.graph


def _execute_or_http_error(
    fn: Callable[[], T],
    *,
    api_limiter: SlidingWindowRateLimiter | None = None,
) -> T:
    try:
        if api_limiter is not None:
            api_limiter.acquire(wait=False)
        return fn()
    except InputGuardrailError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RateLimitExceededError as exc:
        retry_after = str(max(1, math.ceil(exc.retry_after_seconds)))
        raise HTTPException(
            status_code=429,
            detail=str(exc),
            headers={"Retry-After": retry_after},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("API execution error.")
        raise HTTPException(status_code=500, detail=f"Execution failed: {exc}") from exc


def create_app(
    *,
    settings: Settings | None = None,
    graph: Any = None,
    search_client: SearchClient | None = None,
    company_agent: Any = None,
    contact_agent: Any = None,
    res_agent: Any = None,
    writer_agent: Any = None,
) -> FastAPI:
    """Build and configure the FastAPI backend application."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)
    langsmith_active = configure_langsmith(cfg)

    runtime = _RuntimeContainer(
        settings=cfg,
        search_client=search_client,
        graph=graph,
        company_agent=company_agent,
        contact_agent=contact_agent,
        res_agent=res_agent,
        writer_agent=writer_agent,
    )
    api_limiter = SlidingWindowRateLimiter(
        max_calls=cfg.api_rate_limit_calls,
        window_seconds=cfg.api_rate_limit_window_seconds,
        name="api",
        max_wait_seconds=0.0,
    )

    api = FastAPI(
        title="AI GTM Outreach Agent API",
        version="0.1.0",
        description="Multi-agent B2B outreach automation powered by LangChain & LangGraph.",
    )
    api.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_origin_regex=cfg.cors_origin_regex or None,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @api.get("/", tags=["system"])
    def root() -> dict[str, str]:
        return {"service": "SignalReach GTM API", "health": "/health", "docs": "/docs"}

    @api.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            google_configured=bool(cfg.google_api_key),
            groq_configured=bool(cfg.groq_api_key),
            exa_configured=bool(cfg.exa_api_key),
            tavily_configured=bool(cfg.tavily_api_key),
            gemini_model=cfg.gemini_model,
            groq_model=cfg.groq_model,
            langsmith_enabled=langsmith_active,
        )

    @api.get("/api/v1/options", response_model=OptionsResponse, tags=["config"])
    def get_options() -> OptionsResponse:
        agents = [
            AgentSummary(
                key=agent_cfg.key,
                name=agent_cfg.name,
                role=agent_cfg.role,
                tool_names=list(agent_cfg.tool_names),
                temperature=agent_cfg.temperature,
            )
            for agent_cfg in AGENT_CONFIGS.values()
        ]
        return OptionsResponse(
            email_styles=dict(EMAIL_STYLES),
            target_personas=list(TARGET_CONTACT_PERSONAS),
            agents=agents,
        )

    @api.post("/api/v1/outreach/run", response_model=OutreachRunResponse, tags=["outreach"])
    def run_outreach(payload: OutreachRunRequest) -> OutreachRunResponse:
        result = _execute_or_http_error(
            lambda: run_outreach_pipeline(
                target_desc=payload.target_desc,
                offering_desc=payload.offering_desc,
                max_companies=payload.max_companies,
                email_style=payload.email_style,
                sender_context=payload.sender_context,
                settings=cfg,
                graph=runtime.get_graph(),
            ),
            api_limiter=api_limiter,
        )
        return OutreachRunResponse.model_validate(result)

    @api.post("/api/v1/outreach/stream", tags=["outreach"])
    def stream_outreach(payload: OutreachRunRequest) -> StreamingResponse:
        # Validate rate limits, input guardrails, and LLM readiness before opening SSE stream.
        def _prepare() -> None:
            cf_cfg = get_agent_config("company_finder")
            sanitize_user_input(payload.target_desc, field_name="target_desc", max_length=cf_cfg.max_input_chars)
            sanitize_user_input(payload.offering_desc, field_name="offering_desc", max_length=cf_cfg.max_input_chars)
            sanitize_user_input(payload.email_style, field_name="email_style", max_length=300)
            sanitize_user_input(
                payload.sender_context,
                field_name="sender_context",
                max_length=500,
                allow_empty=True,
            )
            if runtime.graph is None and runtime.company_agent is None:
                resolve_agent_models(cf_cfg, settings=cfg)

        _execute_or_http_error(_prepare, api_limiter=api_limiter)

        explicit_graph = (
            runtime.graph
            if (runtime.graph is not None and runtime.company_agent is None)
            else None
        )

        def _event_stream() -> Iterator[str]:
            for event in stream_outreach_pipeline(
                target_desc=payload.target_desc,
                offering_desc=payload.offering_desc,
                max_companies=payload.max_companies,
                email_style=payload.email_style,
                sender_context=payload.sender_context,
                settings=cfg,
                search_rate_limiter=runtime.search_client.rate_limiter,
                llm_rate_limiter=runtime.llm_rate_limiter,
                graph=explicit_graph,
                company_agent=runtime.company_agent,
                contact_agent=runtime.contact_agent,
                res_agent=runtime.res_agent,
                writer_agent=runtime.writer_agent,
            ):
                if event.get("type") == "heartbeat":
                    yield ": keepalive\n\n"
                else:
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            _event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @api.post("/api/v1/agents/companies", response_model=CompanyList, tags=["agents"])
    def find_companies(payload: CompanyFinderRequest) -> CompanyList:
        companies = _execute_or_http_error(
            lambda: run_company_finder(
                runtime.get_company_agent(),
                target_desc=payload.target_desc,
                offering_desc=payload.offering_desc,
                max_companies=payload.max_companies,
            ),
            api_limiter=api_limiter,
        )
        return CompanyList.model_validate({"companies": companies})

    @api.post("/api/v1/agents/contacts", response_model=CompanyContactsList, tags=["agents"])
    def find_contacts(payload: ContactFinderRequest) -> CompanyContactsList:
        companies_data = [c.model_dump() for c in payload.companies]
        contacts = _execute_or_http_error(
            lambda: run_contact_finder(
                runtime.get_contact_agent(),
                companies=companies_data,
                target_desc=payload.target_desc,
                offering_desc=payload.offering_desc,
            ),
            api_limiter=api_limiter,
        )
        return CompanyContactsList.model_validate({"companies": contacts})

    @api.post("/api/v1/agents/research", response_model=CompanyResearchList, tags=["agents"])
    def run_company_research(payload: ResearchRequest) -> CompanyResearchList:
        companies_data = [c.model_dump() for c in payload.companies]
        research = _execute_or_http_error(
            lambda: run_research(runtime.get_research_agent(), companies=companies_data),
            api_limiter=api_limiter,
        )
        return CompanyResearchList.model_validate({"companies": research})

    @api.post("/api/v1/agents/emails", response_model=EmailDraftList, tags=["agents"])
    def draft_emails(payload: EmailWriterRequest) -> EmailDraftList:
        companies_data = [c.model_dump() for c in payload.companies]
        contacts_data = [c.model_dump() for c in payload.contacts]
        research_data = [r.model_dump() for r in payload.research]
        emails = _execute_or_http_error(
            lambda: run_email_writer(
                runtime.get_writer_agent(),
                companies=companies_data,
                contacts=contacts_data,
                research=research_data,
                offering_desc=payload.offering_desc,
                email_style=payload.email_style,
                sender_context=payload.sender_context,
                settings=cfg,
            ),
            api_limiter=api_limiter,
        )
        return EmailDraftList.model_validate({"emails": emails})

    return api


app = create_app()
