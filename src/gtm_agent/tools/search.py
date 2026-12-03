"""Search tools using Exa as primary provider with automatic Tavily fallback."""

from __future__ import annotations

import html
import json
import logging
from collections.abc import Callable, Sequence
from typing import Any
from urllib.parse import urlparse

from langchain_core.tools import BaseTool, tool
from langchain_exa import ExaSearchResults
from langchain_tavily import TavilySearch

from gtm_agent.config.settings import Settings, get_settings
from gtm_agent.guardrails import SlidingWindowRateLimiter

logger = logging.getLogger("gtm_agent.search")

_SNIPPET_CHAR_LIMIT = 1200


def extract_domain(domain_or_url: str) -> str:
    """Normalize a URL or hostname into a bare domain for include_domains filters."""
    raw = domain_or_url.strip()
    if not raw:
        return ""
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    host = (parsed.netloc or parsed.path).split("/")[0].lower()
    return host.removeprefix("www.")


_extract_domain = extract_domain


def _truncate(text: str, limit: int = _SNIPPET_CHAR_LIMIT) -> str:
    clean = " ".join(html.unescape(text).split())
    return clean if len(clean) <= limit else f"{clean[: limit - 3]}..."


def _normalize_exa_results(raw_results: Sequence[Any]) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    for item in raw_results:
        title = item.get("title") if isinstance(item, dict) else getattr(item, "title", "")
        url = item.get("url") if isinstance(item, dict) else getattr(item, "url", "")
        highlights = item.get("highlights") if isinstance(item, dict) else getattr(item, "highlights", None)
        text = item.get("text") if isinstance(item, dict) else getattr(item, "text", "")
        snippet_source = " ".join(highlights) if highlights else (text or "")
        normalized.append(
            {
                "title": str(title or ""),
                "url": str(url or ""),
                "snippet": _truncate(str(snippet_source)),
            }
        )
    return normalized


def _normalize_tavily_results(raw_response: dict[str, Any]) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    for item in raw_response.get("results", []):
        normalized.append(
            {
                "title": str(item.get("title") or ""),
                "url": str(item.get("url") or ""),
                "snippet": _truncate(str(item.get("content") or "")),
            }
        )
    return normalized


class SearchClient:
    """Resilient web search client: attempts Exa first, falls back to Tavily."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        exa_search_fn: Callable[..., list[dict[str, str]]] | None = None,
        tavily_search_fn: Callable[..., list[dict[str, str]]] | None = None,
        rate_limiter: SlidingWindowRateLimiter | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._exa_search_fn = exa_search_fn
        self._tavily_search_fn = tavily_search_fn
        self._exa_tool: ExaSearchResults | None = None
        self.on_event = on_event
        self.rate_limiter = rate_limiter or SlidingWindowRateLimiter(
            max_calls=self.settings.search_rate_limit_calls,
            window_seconds=self.settings.search_rate_limit_window_seconds,
            name="search_tool",
            max_wait_seconds=self.settings.rate_limit_max_wait_seconds,
        )

    def _emit(self, payload: dict[str, Any]) -> None:
        if self.on_event is not None:
            try:
                self.on_event(payload)
            except Exception:
                pass

    def _run_exa(
        self,
        query: str,
        *,
        num_results: int,
        include_domains: list[str] | None,
    ) -> list[dict[str, str]]:
        if self._exa_search_fn is not None:
            return self._exa_search_fn(
                query=query,
                num_results=num_results,
                include_domains=include_domains,
            )
        if not self.settings.exa_api_key:
            raise RuntimeError("EXA_API_KEY is not configured")

        if self._exa_tool is None:
            self._exa_tool = ExaSearchResults(exa_api_key=self.settings.exa_api_key)

        # Call underlying exa_py client directly so errors raise instead of returning repr(e).
        response = self._exa_tool.client.search_and_contents(
            query,
            num_results=num_results,
            text={"max_characters": _SNIPPET_CHAR_LIMIT},
            highlights=True,
            include_domains=include_domains,
        )
        return _normalize_exa_results(getattr(response, "results", []) or [])

    def _run_tavily(
        self,
        query: str,
        *,
        num_results: int,
        include_domains: list[str] | None,
    ) -> list[dict[str, str]]:
        if self._tavily_search_fn is not None:
            return self._tavily_search_fn(
                query=query,
                num_results=num_results,
                include_domains=include_domains,
            )
        if not self.settings.tavily_api_key:
            raise RuntimeError("TAVILY_API_KEY is not configured")

        tavily = TavilySearch(
            tavily_api_key=self.settings.tavily_api_key,
            max_results=num_results,
            search_depth="advanced",
        )
        payload: dict[str, Any] = {"query": query}
        if include_domains:
            payload["include_domains"] = include_domains

        raw = tavily.invoke(payload)
        if isinstance(raw, dict) and "error" in raw:
            raise RuntimeError(str(raw["error"]))
        if not isinstance(raw, dict):
            raise RuntimeError(f"Unexpected Tavily response: {raw!r}")
        return _normalize_tavily_results(raw)

    def search(
        self,
        query: str,
        *,
        num_results: int = 5,
        include_domains: list[str] | None = None,
    ) -> dict[str, Any]:
        """Run query through Exa and transparently fall back to Tavily on errors or empty hits."""
        self.rate_limiter.acquire()
        bounded_results = max(1, min(num_results, 10))
        exa_error: str | None = None

        try:
            exa_hits = self._run_exa(
                query,
                num_results=bounded_results,
                include_domains=include_domains,
            )
            if exa_hits:
                self._emit(
                    {
                        "type": "log",
                        "stage": "search",
                        "provider": "exa",
                        "level": "info",
                        "message": f"Exa returned {len(exa_hits)} hits for {query[:70]!r}",
                    }
                )
                return {"provider": "exa", "query": query, "results": exa_hits}
            exa_error = "Exa returned 0 results"
            logger.info("Exa returned 0 results for %r; falling back to Tavily.", query)
            self._emit(
                {
                    "type": "log",
                    "stage": "search",
                    "provider": "tavily",
                    "level": "warn",
                    "message": f"Exa returned 0 hits; switching to Tavily for {query[:70]!r}",
                }
            )
        except Exception as exc:
            exa_error = str(exc)
            logger.warning("Exa search failed for %r (%s); falling back to Tavily.", query, exc)
            self._emit(
                {
                    "type": "log",
                    "stage": "search",
                    "provider": "tavily",
                    "level": "warn",
                    "message": f"Exa failed ({str(exc)[:80]}); falling back to Tavily",
                }
            )

        try:
            tavily_hits = self._run_tavily(
                query,
                num_results=bounded_results,
                include_domains=include_domains,
            )
            self._emit(
                {
                    "type": "log",
                    "stage": "search",
                    "provider": "tavily",
                    "level": "info",
                    "message": f"Tavily returned {len(tavily_hits)} hits for {query[:70]!r}",
                }
            )
            return {"provider": "tavily", "query": query, "results": tavily_hits}
        except Exception as exc:
            logger.error("Both Exa (%s) and Tavily (%s) failed for %r.", exa_error, exc, query)
            self._emit(
                {
                    "type": "log",
                    "stage": "search",
                    "provider": "none",
                    "level": "error",
                    "message": f"Search failed on both Exa & Tavily for {query[:60]!r}",
                }
            )
            return {
                "provider": "none",
                "query": query,
                "results": [],
                "error": f"Exa error: {exa_error}; Tavily error: {exc}",
            }


def build_search_tools(
    settings: Settings | None = None,
    search_client: SearchClient | None = None,
) -> dict[str, BaseTool]:
    """Create the named LangChain search tools backed by Exa->Tavily failover."""
    client = search_client or SearchClient(settings=settings)

    @tool("search_web")
    def search_web(query: str, num_results: int = 5) -> str:
        """Search the web for B2B companies, leadership roles, and public company details."""
        return json.dumps(client.search(query, num_results=num_results), ensure_ascii=False)

    @tool("search_website")
    def search_website(domain_or_url: str, query: str, num_results: int = 4) -> str:
        """Search inside a specific company website domain for product, pricing, GTM, or team info."""
        domain = _extract_domain(domain_or_url)
        domains = [domain] if domain else None
        return json.dumps(
            client.search(query, num_results=num_results, include_domains=domains),
            ensure_ascii=False,
        )

    @tool("search_reddit")
    def search_reddit(company_name: str, topic: str = "", num_results: int = 5) -> str:
        """Search Reddit discussions about a company for pain points, reviews, and market sentiment."""
        full_query = f"{company_name} {topic}".strip()
        return json.dumps(
            client.search(full_query, num_results=num_results, include_domains=["reddit.com"]),
            ensure_ascii=False,
        )

    return {
        "search_web": search_web,
        "search_website": search_website,
        "search_reddit": search_reddit,
    }


def get_tools_for_names(
    tool_names: Sequence[str],
    *,
    settings: Settings | None = None,
    search_client: SearchClient | None = None,
) -> list[BaseTool]:
    """Resolve configured tool names from agents_config.py into concrete tool instances."""
    if not tool_names:
        return []
    registry = build_search_tools(settings=settings, search_client=search_client)
    resolved: list[BaseTool] = []
    for name in tool_names:
        if name not in registry:
            raise KeyError(f"Unknown tool '{name}' in agents_config. Available: {sorted(registry)}")
        resolved.append(registry[name])
    return resolved
