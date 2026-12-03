"""FastAPI backend endpoint tests."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from gtm_agent.api import create_app
from gtm_agent.config.settings import Settings
from gtm_agent.graph import build_outreach_graph


class _StubAgent:
    def __init__(self, payload: dict[str, Any] | Exception) -> None:
        self.payload = payload

    def invoke(self, inputs: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, Any]:
        if isinstance(self.payload, Exception):
            raise self.payload
        return {"structured_response": self.payload}


def _make_test_client() -> TestClient:
    settings = Settings(
        google_api_key="secret-google",
        groq_api_key="secret-groq",
        exa_api_key="secret-exa",
        tavily_api_key=None,
    )
    company_agent = _StubAgent(
        {"companies": [{"name": "Acme AI", "website": "https://acme.ai", "why_fit": "Strong ICP fit."}]}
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
                        }
                    ],
                }
            ]
        }
    )
    res_agent = _StubAgent(
        {"companies": [{"name": "Acme AI", "insights": ["Launched self-serve enterprise tier."]}]}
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
                    "subject": "Quick note on self-serve GTM",
                    "body": "Hi Maya, noticed Acme AI's enterprise self-serve launch...",
                }
            ]
        }
    )
    graph = build_outreach_graph(
        settings=settings,
        company_agent=company_agent,
        contact_agent=contact_agent,
        res_agent=res_agent,
        writer_agent=writer_agent,
    )
    app = create_app(
        settings=settings,
        graph=graph,
        company_agent=company_agent,
        contact_agent=contact_agent,
        res_agent=res_agent,
        writer_agent=writer_agent,
    )
    return TestClient(app)


def test_health_and_options_never_expose_secrets() -> None:
    client = _make_test_client()

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    body = health_resp.json()
    assert body["status"] == "ok"
    assert body["google_configured"] is True
    assert body["tavily_configured"] is False
    assert "secret-google" not in health_resp.text

    options_resp = client.get("/api/v1/options")
    assert options_resp.status_code == 200
    options = options_resp.json()
    assert "professional" in options["email_styles"]
    assert len(options["target_personas"]) == 4
    assert {a["key"] for a in options["agents"]} == {
        "company_finder",
        "contact_finder",
        "research",
        "email_writer",
    }


def test_full_outreach_endpoint_and_validation() -> None:
    client = _make_test_client()

    bad = client.post(
        "/api/v1/outreach/run",
        json={"target_desc": "AI", "offering_desc": "Outbound", "max_companies": 25},
    )
    assert bad.status_code == 422

    ok = client.post(
        "/api/v1/outreach/run",
        json={
            "target_desc": "Series A AI SaaS",
            "offering_desc": "Outbound GTM automation",
            "max_companies": 2,
            "email_style": "direct",
        },
        headers={"Origin": "http://localhost:5173"},
    )
    assert ok.status_code == 200
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    data = ok.json()
    assert data["companies"][0]["name"] == "Acme AI"
    assert data["emails"][0]["style"] == "direct"


def test_individual_agent_endpoints() -> None:
    client = _make_test_client()

    c_resp = client.post(
        "/api/v1/agents/companies",
        json={"target_desc": "B2B AI", "offering_desc": "GTM", "max_companies": 1},
    )
    assert c_resp.status_code == 200
    companies = c_resp.json()["companies"]
    assert len(companies) == 1

    p_resp = client.post(
        "/api/v1/agents/contacts",
        json={"companies": companies, "target_desc": "B2B AI", "offering_desc": "GTM"},
    )
    assert p_resp.status_code == 200
    contacts = p_resp.json()["companies"]
    assert contacts[0]["contacts"][0]["full_name"] == "Maya Lin"

    r_resp = client.post("/api/v1/agents/research", json={"companies": companies})
    assert r_resp.status_code == 200
    research = r_resp.json()["companies"]
    assert len(research[0]["insights"]) == 1

    e_resp = client.post(
        "/api/v1/agents/emails",
        json={
            "companies": companies,
            "contacts": contacts,
            "research": research,
            "offering_desc": "GTM automation",
            "email_style": "direct",
        },
    )
    assert e_resp.status_code == 200
    assert e_resp.json()["emails"][0]["recipient_email"] == "maya@acme.ai"


def test_missing_keys_returns_503_cleanly() -> None:
    app = create_app(settings=Settings(_env_file=None, google_api_key=None, groq_api_key=None))
    client = TestClient(app)

    resp = client.post(
        "/api/v1/agents/companies",
        json={"target_desc": "B2B SaaS", "offering_desc": "AI SDR", "max_companies": 2},
    )
    assert resp.status_code == 503
    assert "No LLM provider configured" in resp.json()["detail"]


def test_outreach_sse_stream_emits_live_agent_progress() -> None:
    import json

    client = _make_test_client()
    with client.stream(
        "POST",
        "/api/v1/outreach/stream",
        json={
            "target_desc": "Series A AI SaaS",
            "offering_desc": "Outbound GTM automation",
            "max_companies": 2,
            "email_style": "direct",
        },
    ) as resp:
        assert resp.status_code == 200
        events = []
        for line in resp.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))

    event_types = [e["type"] for e in events]
    assert "pipeline_started" in event_types
    assert "pipeline_completed" in event_types
    started_agents = {e["agent"] for e in events if e["type"] == "agent_started"}
    completed_agents = {e["agent"] for e in events if e["type"] == "agent_completed"}
    assert started_agents == {"company_finder", "contact_finder", "research", "email_writer"}
    assert completed_agents == {"company_finder", "contact_finder", "research", "email_writer"}
    assert events[-1]["progress"] == 100
    assert events[-1]["data"]["emails"][0]["company_name"] == "Acme AI"


def test_cors_origins_parses_comma_separated_and_regex(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "https://signalreach.vercel.app/, http://localhost:5173")
    monkeypatch.setenv("CORS_ORIGIN_REGEX", r"^https://.*\.vercel\.app$")

    cfg = Settings(_env_file=None)
    assert cfg.cors_origins == ["https://signalreach.vercel.app", "http://localhost:5173"]

    app = create_app(settings=cfg)
    client = TestClient(app)

    preview_resp = client.get("/health", headers={"Origin": "https://signalreach-git-main.vercel.app"})
    assert preview_resp.status_code == 200
    assert preview_resp.headers.get("access-control-allow-origin") == "https://signalreach-git-main.vercel.app"


def test_default_vercel_cors_allows_preflight_and_health() -> None:
    app = create_app(settings=Settings(_env_file=None))
    client = TestClient(app)

    origin = "https://signal-reach-ai-gtm-outreach-agent.vercel.app"
    preflight = client.options(
        "/api/v1/outreach/stream",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == origin

    health_resp = client.get("/health", headers={"Origin": origin})
    assert health_resp.status_code == 200
    assert health_resp.headers.get("access-control-allow-origin") == origin
