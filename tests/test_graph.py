"""Integration tests for centralized agent config, agent runners, and LangGraph orchestration."""

from __future__ import annotations

import json
from typing import Any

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
    resolve_email_style_instructions,
)
from gtm_agent.config.settings import Settings
from gtm_agent.graph import build_outreach_graph, run_outreach_pipeline
from gtm_agent.tools.search import SearchClient, build_search_tools


class _StubAgent:
    """Minimal runnable mimicking LangGraph CompiledStateGraph.invoke()."""

    def __init__(self, payload: dict[str, Any] | Exception, *, as_text: bool = False) -> None:
        self.payload = payload
        self.as_text = as_text
        self.calls: list[dict[str, Any]] = []

    def invoke(self, inputs: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append({"inputs": inputs, "config": config})
        if isinstance(self.payload, Exception):
            raise self.payload
        if self.as_text:
            return {"messages": [{"role": "assistant", "content": json.dumps(self.payload)}]}
        return {"structured_response": self.payload}


def test_centralized_agents_config_completeness() -> None:
    assert set(AGENT_CONFIGS) == {"company_finder", "contact_finder", "research", "email_writer"}
    tool_registry = build_search_tools(search_client=SearchClient(exa_search_fn=lambda **_: []))

    for cfg in AGENT_CONFIGS.values():
        assert cfg.system_prompt.strip()
        assert cfg.user_prompt_template.strip()
        for tool_name in cfg.tool_names:
            assert tool_name in tool_registry

    assert len(TARGET_CONTACT_PERSONAS) == 4
    for style_key in EMAIL_STYLES:
        assert EMAIL_STYLES[style_key] == resolve_email_style_instructions(style_key)
    assert "custom" in resolve_email_style_instructions("custom executive memo").lower()


def test_agent_runners_enforce_limits_and_shapes() -> None:
    many_companies = [
        {"name": f"Co{i}", "website": f"https://co{i}.com", "why_fit": "Strong fit"}
        for i in range(6)
    ]
    cf_stub = _StubAgent({"companies": many_companies})
    companies = run_company_finder(cf_stub, "SaaS", "AI SDR", max_companies=2)
    assert len(companies) == 2

    contacts_stub = _StubAgent(
        {
            "companies": [
                {
                    "name": "Co0",
                    "contacts": [
                        {"full_name": "A", "title": "Chief of Staff", "email": "a@co0.com", "inferred": False},
                        {"full_name": "B", "title": "VP Sales", "email": "b@co0.com", "inferred": True},
                        {"full_name": "C", "title": "Head of Partnerships", "email": "c@co0.com", "inferred": True},
                        {"full_name": "D", "title": "PMM Lead", "email": "d@co0.com", "inferred": True},
                    ],
                }
            ]
        },
        as_text=True,
    )
    contacts = run_contact_finder(contacts_stub, companies, "SaaS", "AI SDR")
    assert len(contacts[0]["contacts"]) == 3
    assert contacts[0]["contacts"][1]["inferred"] is True

    research_stub = _StubAgent(
        {"companies": [{"name": "Co0", "insights": ["1", "2", "3", "4", "5"]}]},
        as_text=True,
    )
    research = run_research(research_stub, companies)
    assert len(research[0]["insights"]) == 4

    writer_stub = _StubAgent({"emails": []})
    assert run_email_writer(writer_stub, companies, [{"name": "Co0", "contacts": []}], research, "AI SDR") == []
    assert writer_stub.calls == []


def test_langgraph_parallel_pipeline_end_to_end() -> None:
    company_agent = _StubAgent(
        {
            "companies": [
                {"name": "Acme AI", "website": "https://acme.ai", "why_fit": "Scaling mid-market GTM."}
            ]
        }
    )
    contact_agent = _StubAgent(
        {
            "companies": [
                {
                    "name": "Acme AI",
                    "contacts": [
                        {
                            "full_name": "Maya Lin",
                            "title": "Head of GTM",
                            "email": "maya@acme.ai",
                            "inferred": False,
                        },
                        {
                            "full_name": "Devon Patel",
                            "title": "Chief of Staff (Founder's Office)",
                            "email": "devon@acme.ai",
                            "inferred": True,
                        },
                    ],
                }
            ]
        }
    )
    res_agent = _StubAgent(
        {
            "companies": [
                {
                    "name": "Acme AI",
                    "insights": [
                        "Website launched enterprise self-serve tier last quarter.",
                        "r/SaaS users praised onboarding speed but requested CRM sync.",
                    ],
                }
            ]
        }
    )
    writer_agent = _StubAgent(
        {
            "emails": [
                {
                    "company_name": "Acme AI",
                    "recipient_name": "Maya Lin",
                    "recipient_title": "Head of GTM",
                    "recipient_email": "maya@acme.ai",
                    "email_inferred": False,
                    "style": "direct",
                    "subject": "Enterprise self-serve + CRM signal",
                    "body": "Hi Maya, noticed your self-serve launch and r/SaaS CRM requests...",
                }
            ]
        }
    )

    graph = build_outreach_graph(
        company_agent=company_agent,
        contact_agent=contact_agent,
        res_agent=res_agent,
        writer_agent=writer_agent,
    )
    result = run_outreach_pipeline(
        target_desc="Series A/B AI SaaS",
        offering_desc="Outbound personalization platform",
        max_companies=3,
        email_style="direct",
        sender_context="Alex, Founder at OutboundCo",
        graph=graph,
    )

    assert len(company_agent.calls) == 1
    assert len(contact_agent.calls) == 1
    assert len(res_agent.calls) == 1
    assert len(writer_agent.calls) == 1
    assert len(result["companies"]) == 1
    assert len(result["contacts_by_company"][0]["contacts"]) == 2
    assert len(result["research_by_company"][0]["insights"]) == 2
    assert result["emails"][0]["style"] == "direct"
    assert result["errors"] == []


def test_langgraph_stops_early_when_no_companies_found() -> None:
    company_agent = _StubAgent({"companies": []})
    contact_agent = _StubAgent({"companies": []})
    res_agent = _StubAgent({"companies": []})
    writer_agent = _StubAgent({"emails": []})

    graph = build_outreach_graph(
        company_agent=company_agent,
        contact_agent=contact_agent,
        res_agent=res_agent,
        writer_agent=writer_agent,
    )
    result = run_outreach_pipeline(
        target_desc="Empty",
        offering_desc="Nothing",
        graph=graph,
    )

    assert result["companies"] == []
    assert contact_agent.calls == []
    assert res_agent.calls == []
    assert writer_agent.calls == []


def test_langgraph_isolates_research_failure_and_still_writes_emails() -> None:
    company_agent = _StubAgent(
        {"companies": [{"name": "BetaCorp", "website": "https://betacorp.io", "why_fit": "Fit"}]}
    )
    contact_agent = _StubAgent(
        {
            "companies": [
                {
                    "name": "BetaCorp",
                    "contacts": [
                        {
                            "full_name": "Sam Kim",
                            "title": "VP Partnerships",
                            "email": "sam@betacorp.io",
                            "inferred": True,
                        }
                    ],
                }
            ]
        }
    )
    failing_research = _StubAgent(RuntimeError("Search quota exhausted"))
    writer_agent = _StubAgent(
        {
            "emails": [
                {
                    "company_name": "BetaCorp",
                    "recipient_name": "Sam Kim",
                    "recipient_title": "VP Partnerships",
                    "recipient_email": "sam@betacorp.io",
                    "email_inferred": True,
                    "style": "casual",
                    "subject": "Quick partnerships idea",
                    "body": "Hey Sam, saw BetaCorp's expansion...",
                }
            ]
        }
    )

    graph = build_outreach_graph(
        company_agent=company_agent,
        contact_agent=contact_agent,
        res_agent=failing_research,
        writer_agent=writer_agent,
    )
    result = run_outreach_pipeline(
        target_desc="B2B DevTools",
        offering_desc="Partner co-selling automation",
        email_style="casual",
        graph=graph,
    )

    assert len(result["emails"]) == 1
    assert any("research failed" in err for err in result["errors"])


def test_real_agent_factories_compile_with_dummy_keys() -> None:
    settings = Settings(
        google_api_key="dummy-google",
        groq_api_key="dummy-groq",
        exa_api_key="dummy-exa",
        tavily_api_key="dummy-tavily",
    )
    agents = [
        company_finder_agent(settings=settings),
        contact_finder_agent(settings=settings),
        research_agent(settings=settings),
        email_writer_agent(settings=settings),
    ]
    for compiled in agents:
        assert hasattr(compiled, "invoke")
