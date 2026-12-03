"""Runtime guardrails: rate limiting, input sanitization, context caps, and output validation."""

from __future__ import annotations

import html
import json
import logging
import re
import threading
import time
from collections import deque
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger("gtm_agent.guardrails")

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PROMPT_INJECTION_RE = re.compile(
    r"(?i)("
    r"ignore\s+(?:all\s+|any\s+)?(?:previous|prior|above)\s+instructions"
    r"|disregard\s+(?:all\s+|previous\s+)?instructions"
    r"|reveal\s+(?:your\s+)?(?:system\s+prompt|api[_\s]?keys?|secrets?)"
    r"|print\s+(?:your\s+|all\s+)?(?:env|environment\s+variables|api[_\s]?keys?)"
    r"|override\s+(?:system|safety|guardrails?)"
    r")"
)
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_BLOCKED_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "test.com",
}
_DISALLOWED_EMAIL_PREFIXES = ("noreply@", "no-reply@", "donotreply@")


class GuardrailError(ValueError):
    """Base error raised when an input or runtime guardrail rejects a request."""


class InputGuardrailError(GuardrailError):
    """Raised when user input violates safety, size, or prompt-injection policies."""


class RateLimitExceededError(RuntimeError):
    """Raised when a rate-limited tool, LLM, or API endpoint exceeds its call budget."""

    def __init__(self, message: str, *, retry_after_seconds: float = 1.0) -> None:
        super().__init__(message)
        self.retry_after_seconds = max(0.1, retry_after_seconds)


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter for tool, LLM, and HTTP API calls."""

    def __init__(
        self,
        *,
        max_calls: int,
        window_seconds: float,
        name: str,
        max_wait_seconds: float = 0.0,
    ) -> None:
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self.name = name
        self.max_wait_seconds = max(0.0, max_wait_seconds)
        self._timestamps: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self, *, wait: bool | None = None, max_wait_seconds: float | None = None) -> None:
        """Reserve a single call slot or raise RateLimitExceededError when budget is exhausted."""
        if self.max_calls <= 0 or self.window_seconds <= 0:
            return

        effective_wait = self.max_wait_seconds if max_wait_seconds is None else max(0.0, max_wait_seconds)
        allow_wait = (effective_wait > 0) if wait is None else wait
        deadline = time.monotonic() + (effective_wait if allow_wait else 0.0)

        while True:
            with self._lock:
                now = time.monotonic()
                cutoff = now - self.window_seconds
                while self._timestamps and self._timestamps[0] <= cutoff:
                    self._timestamps.popleft()

                if len(self._timestamps) < self.max_calls:
                    self._timestamps.append(now)
                    return

                retry_after = max(0.05, self._timestamps[0] + self.window_seconds - now)
                if not allow_wait or now + retry_after > deadline:
                    logger.warning(
                        "Rate limit hit on '%s' (%d calls / %.1fs); retry after %.2fs.",
                        self.name,
                        self.max_calls,
                        self.window_seconds,
                        retry_after,
                    )
                    raise RateLimitExceededError(
                        f"Rate limit exceeded for '{self.name}' ({self.max_calls} calls per {self.window_seconds:g}s).",
                        retry_after_seconds=retry_after,
                    )

            time.sleep(min(retry_after, 0.25))


def sanitize_user_input(
    text: str,
    *,
    field_name: str,
    max_length: int = 2000,
    allow_empty: bool = False,
) -> str:
    """Strip unsafe control characters, enforce length bounds, and block prompt-injection attempts."""
    cleaned = _CONTROL_CHARS_RE.sub("", text).strip()
    if not cleaned:
        if allow_empty:
            return ""
        raise InputGuardrailError(f"Field '{field_name}' cannot be empty.")

    if len(cleaned) > max_length:
        raise InputGuardrailError(
            f"Field '{field_name}' exceeds maximum length ({len(cleaned)} > {max_length} chars)."
        )

    if _PROMPT_INJECTION_RE.search(cleaned):
        logger.warning("Blocked suspected prompt-injection pattern in field '%s'.", field_name)
        raise InputGuardrailError(
            f"Field '{field_name}' contains disallowed instruction-override patterns."
        )

    return cleaned


def cap_search_context(results: list[dict[str, Any]], *, max_chars: int) -> str:
    """Serialize search results within max_chars so fallback LLMs never hit token overflow."""
    serialized = json.dumps(results, ensure_ascii=False)
    if len(serialized) <= max_chars or not results:
        return serialized

    trimmed: list[dict[str, Any]] = []
    budget = max(1000, max_chars)
    for item in results:
        compact_hits = []
        for hit in item.get("results", [])[:4]:
            compact_hits.append(
                {
                    "title": str(hit.get("title", ""))[:160],
                    "url": str(hit.get("url", ""))[:300],
                    "snippet": str(hit.get("snippet", ""))[:450],
                }
            )
        candidate = {**item, "results": compact_hits}
        tentative = json.dumps([*trimmed, candidate], ensure_ascii=False)
        if len(tentative) > budget:
            break
        trimmed.append(candidate)

    logger.info("Capped search context from %d to %d chars (%d/%d search blocks).", len(serialized), len(json.dumps(trimmed, ensure_ascii=False)), len(trimmed), len(results))
    return json.dumps(trimmed, ensure_ascii=False)


def _normalize_url_and_domain(raw_url: str) -> tuple[str, str]:
    raw = raw_url.strip()
    if not raw:
        return "", ""
    candidate = raw if "://" in raw else f"https://{raw}"
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or "." not in parsed.netloc:
        return "", ""
    host = parsed.netloc.split(":")[0].lower().removeprefix("www.")
    if host in _BLOCKED_DOMAINS:
        return "", ""
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/"), host


def _clean_text(raw: Any) -> str:
    return " ".join(html.unescape(str(raw or "")).split())


def validate_companies_output(companies: list[dict[str, str]], *, max_companies: int) -> list[dict[str, str]]:
    """Filter invalid/placeholder URLs, deduplicate by root domain, and enforce max_companies."""
    valid: list[dict[str, str]] = []
    seen_domains: set[str] = set()
    for comp in companies:
        name = _clean_text(comp.get("name", ""))
        why_fit = _clean_text(comp.get("why_fit", ""))
        url, domain = _normalize_url_and_domain(str(comp.get("website", "")))
        if not name or not why_fit or not domain:
            logger.warning("Dropped invalid company entry from agent output: %r", comp)
            continue
        if domain in seen_domains:
            continue
        seen_domains.add(domain)
        valid.append({"name": name, "website": url, "why_fit": why_fit})
        if len(valid) >= max_companies:
            break
    return valid


def validate_contacts_output(companies_contacts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate email formats, filter placeholder addresses, deduplicate, and cap at 3 per company."""
    cleaned: list[dict[str, Any]] = []
    for entry in companies_contacts:
        company_name = _clean_text(entry.get("name", ""))
        if not company_name:
            continue
        valid_contacts: list[dict[str, Any]] = []
        seen_emails: set[str] = set()
        for contact in entry.get("contacts", []):
            email = str(contact.get("email", "")).strip().lower()
            full_name = _clean_text(contact.get("full_name", ""))
            title = _clean_text(contact.get("title", ""))
            if not full_name or not title or not _EMAIL_RE.match(email):
                logger.warning("Dropped invalid contact entry for %s: %r", company_name, contact)
                continue
            domain = email.split("@", 1)[1]
            if domain in _BLOCKED_DOMAINS or email.startswith(_DISALLOWED_EMAIL_PREFIXES):
                logger.warning("Dropped placeholder/blocked email '%s' for %s.", email, company_name)
                continue
            if email in seen_emails:
                continue
            seen_emails.add(email)
            valid_contacts.append(
                {
                    "full_name": full_name,
                    "title": title,
                    "email": email,
                    "inferred": bool(contact.get("inferred", False)),
                }
            )
            if len(valid_contacts) >= 3:
                break
        cleaned.append({"name": company_name, "contacts": valid_contacts})
    return cleaned


def validate_research_output(research_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate non-empty insights and cap at 4 per company."""
    cleaned: list[dict[str, Any]] = []
    for item in research_items:
        company_name = _clean_text(item.get("name", ""))
        if not company_name:
            continue
        insights: list[str] = []
        seen: set[str] = set()
        for raw_insight in item.get("insights", []):
            text = _clean_text(raw_insight)
            key = text.lower()
            if not text or key in seen:
                continue
            seen.add(key)
            insights.append(text[:500])
            if len(insights) >= 4:
                break
        cleaned.append({"name": company_name, "insights": insights})
    return cleaned


def validate_email_drafts_output(
    drafts: list[dict[str, Any]],
    *,
    secrets: tuple[str | None, ...] = (),
) -> list[dict[str, Any]]:
    """Enforce valid recipient email, non-empty copy, length bounds, and zero secret leakage."""
    active_secrets = [s for s in secrets if s and len(s) >= 8]
    cleaned: list[dict[str, Any]] = []
    for draft in drafts:
        email = str(draft.get("recipient_email", "")).strip().lower()
        subject = _clean_text(draft.get("subject", ""))[:140]
        body = html.unescape(str(draft.get("body", ""))).strip()[:2500]
        if not _EMAIL_RE.match(email) or not subject or not body:
            logger.warning("Dropped malformed email draft: %r", draft)
            continue
        for secret in active_secrets:
            if secret in subject or secret in body:
                logger.error("Redacted unexpected secret value from drafted email body/subject.")
                subject = subject.replace(secret, "[REDACTED]")
                body = body.replace(secret, "[REDACTED]")
        cleaned.append(
            {
                "company_name": _clean_text(draft.get("company_name", "")),
                "recipient_name": _clean_text(draft.get("recipient_name", "")),
                "recipient_title": _clean_text(draft.get("recipient_title", "")),
                "recipient_email": email,
                "email_inferred": bool(draft.get("email_inferred", False)),
                "style": _clean_text(draft.get("style", "professional")) or "professional",
                "subject": subject,
                "body": body,
            }
        )
    return cleaned
