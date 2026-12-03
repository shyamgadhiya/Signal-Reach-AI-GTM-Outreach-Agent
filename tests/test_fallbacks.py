"""Unit tests for Gemini->Groq LLM fallback, Exa->Tavily search fallback, and JSON extraction."""

from __future__ import annotations

import json
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from pydantic import BaseModel

from gtm_agent.agents.base import extract_json_or_raise
from gtm_agent.config.agents_config import get_agent_config
from gtm_agent.config.settings import Settings
from gtm_agent.llm import build_fallback_middleware, resolve_agent_models
from gtm_agent.tools.search import SearchClient, build_search_tools


class _FailingChatModel(BaseChatModel):
    model_name: str = "fake-gemini"

    @property
    def _llm_type(self) -> str:
        return "fake-gemini"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return self

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        raise RuntimeError("429 RESOURCE_EXHAUSTED from Gemini")


class _SuccessChatModel(BaseChatModel):
    model_name: str = "fake-groq"
    reply_text: str = '{"answer": "ok-from-groq"}'

    @property
    def _llm_type(self) -> str:
        return "fake-groq"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return self

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.reply_text))])


class _SimpleOutput(BaseModel):
    answer: str


def test_resolve_agent_models_both_keys() -> None:
    cfg = get_agent_config("company_finder")
    settings = Settings(google_api_key="g-key", groq_api_key="q-key")

    primary, fallbacks = resolve_agent_models(cfg, settings=settings)

    assert isinstance(primary, ChatGoogleGenerativeAI)
    assert len(fallbacks) == 1
    assert isinstance(fallbacks[0], ChatGroq)
    assert len(build_fallback_middleware(fallbacks)) == 2


def test_resolve_agent_models_single_and_missing_keys() -> None:
    cfg = get_agent_config("research")

    gemini_only, fb1 = resolve_agent_models(
        cfg, Settings(_env_file=None, google_api_key="g-key", groq_api_key=None)
    )
    assert isinstance(gemini_only, ChatGoogleGenerativeAI)
    assert fb1 == []

    groq_only, fb2 = resolve_agent_models(
        cfg, Settings(_env_file=None, google_api_key=None, groq_api_key="q-key")
    )
    assert isinstance(groq_only, ChatGroq)
    assert fb2 == []

    with pytest.raises(ValueError, match="No LLM provider configured"):
        resolve_agent_models(cfg, Settings(_env_file=None, google_api_key=None, groq_api_key=None))


def test_create_agent_falls_back_from_primary_to_secondary(caplog: pytest.LogCaptureFixture) -> None:
    primary = _FailingChatModel()
    fallback = _SuccessChatModel()
    middleware = build_fallback_middleware([fallback])

    agent = create_agent(
        model=primary,
        tools=[],
        system_prompt="Return JSON.",
        middleware=middleware,
    )
    with caplog.at_level("WARNING"):
        result = agent.invoke({"messages": [{"role": "user", "content": "test"}]})

    assert result["messages"][-1].content == '{"answer": "ok-from-groq"}'
    assert "triggering fallback" in caplog.text


def test_search_client_exa_primary_then_tavily_fallback() -> None:
    calls: list[str] = []

    def ok_exa(**kwargs: Any) -> list[dict[str, str]]:
        calls.append("exa")
        return [{"title": "Acme", "url": "https://acme.com", "snippet": "B2B SaaS"}]

    def fail_exa(**kwargs: Any) -> list[dict[str, str]]:
        calls.append("exa_fail")
        raise RuntimeError("Exa 429 rate limit")

    def ok_tavily(**kwargs: Any) -> list[dict[str, str]]:
        calls.append("tavily")
        return [{"title": "Acme Tavily", "url": "https://acme.com", "snippet": "Fallback hit"}]

    primary_client = SearchClient(exa_search_fn=ok_exa, tavily_search_fn=ok_tavily)
    res_primary = primary_client.search("acme")
    assert res_primary["provider"] == "exa"
    assert calls == ["exa"]

    calls.clear()
    fallback_client = SearchClient(exa_search_fn=fail_exa, tavily_search_fn=ok_tavily)
    res_fallback = fallback_client.search("acme")
    assert res_fallback["provider"] == "tavily"
    assert res_fallback["results"][0]["title"] == "Acme Tavily"
    assert calls == ["exa_fail", "tavily"]


def test_search_client_empty_exa_triggers_tavily_and_double_failure_returns_error() -> None:
    client_empty_exa = SearchClient(
        exa_search_fn=lambda **_: [],
        tavily_search_fn=lambda **_: [{"title": "Reddit Thread", "url": "https://reddit.com/r/saas/1", "snippet": "Great"}],
    )
    res = client_empty_exa.search("acme reddit")
    assert res["provider"] == "tavily"
    assert len(res["results"]) == 1

    def boom(**_: Any) -> list[dict[str, str]]:
        raise RuntimeError("down")

    broken_client = SearchClient(exa_search_fn=boom, tavily_search_fn=boom)
    err_res = broken_client.search("acme")
    assert err_res["provider"] == "none"
    assert err_res["results"] == []
    assert "Exa error" in err_res["error"]


def test_website_and_reddit_tools_scope_domains() -> None:
    captured: list[dict[str, Any]] = []

    def fake_exa(**kwargs: Any) -> list[dict[str, str]]:
        captured.append(kwargs)
        return [{"title": "Hit", "url": "https://example.com", "snippet": "Detail"}]

    tools = build_search_tools(search_client=SearchClient(exa_search_fn=fake_exa))

    website_payload = json.loads(tools["search_website"].invoke({"domain_or_url": "https://www.Acme.io/pricing", "query": "pricing"}))
    assert website_payload["provider"] == "exa"
    assert captured[0]["include_domains"] == ["acme.io"]

    reddit_payload = json.loads(tools["search_reddit"].invoke({"company_name": "Acme", "topic": "onboarding"}))
    assert reddit_payload["provider"] == "exa"
    assert captured[1]["include_domains"] == ["reddit.com"]
    assert captured[1]["query"] == "Acme onboarding"


def test_extract_json_or_raise_handles_fences_and_prose() -> None:
    assert extract_json_or_raise('{"companies": [{"name": "A"}]}') == {"companies": [{"name": "A"}]}

    fenced = 'Sure! Here is the JSON:\n```json\n{"companies": [{"name": "B"}]}\n```\nHope that helps.'
    assert extract_json_or_raise(fenced) == {"companies": [{"name": "B"}]}

    prose = 'Result -> {"companies": [{"name": "C", "meta": {"ok": true}}]} done.'
    assert extract_json_or_raise(prose) == {"companies": [{"name": "C", "meta": {"ok": True}}]}

    with pytest.raises(ValueError):
        extract_json_or_raise("No json here at all")


class _SpyGroqFallback(ChatGroq):
    """ChatGroq subclass recording bind/generate calls without hitting Groq network."""

    recorded_kwargs: list[dict[str, Any]] = []
    recorded_prompts: list[str] = []

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        self.recorded_kwargs.append(dict(kwargs))
        self.recorded_prompts.append(" ".join(str(m.content) for m in messages))
        payload = (
            "<think>Evaluating grounded search results.</think>\n"
            '{"companies": [{"name": "Klaviyo", "website": "https://klaviyo.com", '
            '"why_fit": "Marketing automation platform grounded in search results."}]}'
        )
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=payload))])


def test_grounded_langgraph_agent_falls_back_to_groq_without_tool_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from gtm_agent.agents.company_finder import company_finder_agent, run_company_finder

    spy_fallback = _SpyGroqFallback(model="qwen/qwen3.8-27b", groq_api_key="dummy-groq")
    failing_primary = _FailingChatModel()
    monkeypatch.setattr(
        "gtm_agent.llm.resolve_agent_models",
        lambda cfg, settings=None: (failing_primary, [spy_fallback]),
    )

    search_client = SearchClient(
        exa_search_fn=lambda **_: (_ for _ in ()).throw(RuntimeError("Exa timeout")),
        tavily_search_fn=lambda **_: [
            {"title": "Klaviyo", "url": "https://klaviyo.com", "snippet": "Marketing automation for B2B/B2C."}
        ],
    )
    agent = company_finder_agent(
        settings=Settings(_env_file=None, google_api_key="g", groq_api_key="q"),
        search_client=search_client,
    )
    companies = run_company_finder(agent, "startups working on marketing", "string", 3)

    assert len(companies) == 1
    assert companies[0]["name"] == "Klaviyo"
    assert spy_fallback.recorded_kwargs
    for kwargs in spy_fallback.recorded_kwargs:
        assert "tools" not in kwargs
        assert kwargs.get("response_format") == {"type": "json_object"}
    assert "Klaviyo" in spy_fallback.recorded_prompts[0]
    assert "tavily" in spy_fallback.recorded_prompts[0]
