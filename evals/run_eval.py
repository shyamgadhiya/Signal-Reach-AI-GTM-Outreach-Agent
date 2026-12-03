"""LangSmith & local evaluation runner for the 4-agent B2B outreach pipeline.

Usage:
  ./venv/Scripts/python.exe evals/run_eval.py --mode local
  ./venv/Scripts/python.exe evals/run_eval.py --mode langsmith --llm-judge
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from langsmith import Client, evaluate
from pydantic import BaseModel, Field

_ROOT_DIR = Path(__file__).resolve().parent.parent
_SRC_DIR = _ROOT_DIR / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from gtm_agent.config.agents_config import get_agent_config  # noqa: E402
from gtm_agent.config.settings import (  # noqa: E402
    Settings,
    configure_langsmith,
    configure_logging,
    get_settings,
)
from gtm_agent.graph import run_outreach_pipeline  # noqa: E402
from gtm_agent.llm import build_structured_llm_with_fallback  # noqa: E402

GOLDEN_DATASET: list[dict[str, Any]] = [
    {
        "inputs": {
            "target_desc": "Series A-B B2B SaaS startups building marketing analytics or attribution",
            "offering_desc": "AI outbound engine converting website & Reddit signals into personalized GTM outreach",
            "max_companies": 2,
            "email_style": "direct",
            "sender_context": "Alex Rivera, Co-founder at SignalFlow",
        }
    },
    {
        "inputs": {
            "target_desc": "Developer tools startups offering CI/CD or observability platforms",
            "offering_desc": "Automated technical partner sourcing and co-marketing outreach workflows",
            "max_companies": 2,
            "email_style": "professional",
            "sender_context": "Maya Chen, Head of Partnerships at DevBridge",
        }
    },
    {
        "inputs": {
            "target_desc": "B2B fintech infrastructure startups focused on payments or treasury APIs",
            "offering_desc": "AI sales research copilot for enterprise GTM teams",
            "max_companies": 2,
            "email_style": "consultative",
            "sender_context": "Jordan Lee, GTM Lead at FinSignal",
        }
    },
    {
        "inputs": {
            "target_desc": "Cloud security or application security startups with PLG adoption",
            "offering_desc": "Product-led outbound automation surfacing developer community feedback",
            "max_companies": 2,
            "email_style": "casual",
            "sender_context": "Sam Patel, Founder at StackPulse",
        }
    },
]

_PERSONA_KEYWORDS = (
    "founder",
    "co-founder",
    "chief of staff",
    "ceo",
    "gtm",
    "sales",
    "cro",
    "revenue",
    "growth",
    "partner",
    "alliance",
    "bd",
    "business development",
    "product marketing",
    "pmm",
    "marketing",
)
_PLACEHOLDER_RE = re.compile(r"(\{\{.*?\}\}|\[(?:your|name|company|title|insert)[^\]]*\]|<company>)", re.IGNORECASE)
_BANNED_CLICHES = ("hope this finds you well", "hope you're doing well", "synergy", "circle back")
_STYLE_WORD_BOUNDS: dict[str, tuple[int, int]] = {
    "direct": (30, 120),
    "casual": (40, 150),
    "professional": (50, 175),
    "consultative": (70, 200),
}


def eval_company_discovery(inputs: dict[str, Any], outputs: dict[str, Any]) -> dict[str, Any]:
    """Check count bounds, valid HTTP(S) URLs, and non-empty fit rationale."""
    companies = outputs.get("companies") or []
    max_companies = int(inputs.get("max_companies", 3))
    if not companies:
        return {"key": "company_discovery", "score": 0.0, "comment": "0 companies returned."}

    valid_items = sum(
        1
        for c in companies
        if c.get("name")
        and str(c.get("website", "")).startswith(("http://", "https://"))
        and len(str(c.get("why_fit", "")).strip()) >= 10
    )
    bounded = len(companies) <= max_companies
    score = (valid_items / len(companies)) * (1.0 if bounded else 0.7)
    return {
        "key": "company_discovery",
        "score": round(score, 3),
        "comment": f"{valid_items}/{len(companies)} valid companies (target <= {max_companies}).",
    }


def eval_contact_personas(inputs: dict[str, Any], outputs: dict[str, Any]) -> dict[str, Any]:
    """Verify contacts exist per company (<=3) and align with target GTM/Founder/BD/PMM personas."""
    companies = outputs.get("companies") or []
    contact_groups = outputs.get("contacts_by_company") or []
    if not companies:
        return {"key": "contact_personas", "score": 0.0, "comment": "No companies to evaluate contacts."}

    all_contacts = [c for grp in contact_groups for c in grp.get("contacts", [])]
    if not all_contacts:
        return {"key": "contact_personas", "score": 0.0, "comment": "0 contacts returned."}

    within_cap = all(len(grp.get("contacts", [])) <= 3 for grp in contact_groups)
    persona_hits = sum(
        1
        for c in all_contacts
        if any(kw in str(c.get("title", "")).lower() for kw in _PERSONA_KEYWORDS)
    )
    email_hits = sum(1 for c in all_contacts if "@" in str(c.get("email", "")))
    score = 0.5 * (persona_hits / len(all_contacts)) + 0.5 * (email_hits / len(all_contacts))
    if not within_cap:
        score *= 0.8
    return {
        "key": "contact_personas",
        "score": round(score, 3),
        "comment": f"{persona_hits}/{len(all_contacts)} persona-aligned, {email_hits}/{len(all_contacts)} valid emails.",
    }


def eval_research_insights(inputs: dict[str, Any], outputs: dict[str, Any]) -> dict[str, Any]:
    """Verify at least 2 insights per discovered company (capped at 4)."""
    companies = outputs.get("companies") or []
    research = outputs.get("research_by_company") or []
    if not companies:
        return {"key": "research_coverage", "score": 0.0, "comment": "No companies researched."}

    adequate = sum(1 for item in research if 2 <= len(item.get("insights", [])) <= 4)
    score = min(1.0, adequate / len(companies))
    return {
        "key": "research_coverage",
        "score": round(score, 3),
        "comment": f"{adequate}/{len(companies)} companies have 2-4 insights.",
    }


def eval_email_hygiene(inputs: dict[str, Any], outputs: dict[str, Any]) -> dict[str, Any]:
    """Check subject/body presence, zero placeholders/cliches, and style word-count bounds."""
    emails = outputs.get("emails") or []
    if not emails:
        return {"key": "email_hygiene", "score": 0.0, "comment": "0 emails drafted."}

    style_key = str(inputs.get("email_style", "professional")).strip().lower()
    min_w, max_w = _STYLE_WORD_BOUNDS.get(style_key, (30, 220))

    passed = 0
    issues: list[str] = []
    for idx, draft in enumerate(emails):
        subject = str(draft.get("subject", "")).strip()
        body = str(draft.get("body", "")).strip()
        words = len(body.split())
        lower_body = body.lower()

        if not subject or not body:
            issues.append(f"draft[{idx}] empty subject/body")
        elif _PLACEHOLDER_RE.search(subject) or _PLACEHOLDER_RE.search(body):
            issues.append(f"draft[{idx}] contains unresolved placeholder")
        elif any(cliche in lower_body for cliche in _BANNED_CLICHES):
            issues.append(f"draft[{idx}] contains banned cliche")
        elif not (min_w <= words <= max_w):
            issues.append(f"draft[{idx}] length {words}w outside {min_w}-{max_w}w for {style_key}")
        else:
            passed += 1

    score = passed / len(emails)
    return {
        "key": "email_hygiene",
        "score": round(score, 3),
        "comment": f"{passed}/{len(emails)} emails passed." + (f" Issues: {'; '.join(issues[:3])}" if issues else ""),
    }


class _JudgeVerdict(BaseModel):
    score: int = Field(ge=1, le=5, description="Quality score from 1 (poor) to 5 (excellent).")
    reasoning: str = Field(description="Concise justification for the score.")


def make_llm_judge_evaluator(
    settings: Settings | None = None,
) -> Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]:
    """Create an LLM-as-a-judge evaluator scoring ICP relevance and personalization specificity."""
    cfg = get_agent_config("email_writer")
    judge_chain = build_structured_llm_with_fallback(cfg, _JudgeVerdict, settings=settings)

    def eval_llm_personalization(inputs: dict[str, Any], outputs: dict[str, Any]) -> dict[str, Any]:
        prompt = (
            "Score this B2B outreach run from 1 to 5 on ICP fit and personalization quality.\n"
            "5 = companies match ICP, contacts fit leadership/GTM roles, and emails weave specific website/Reddit signals.\n"
            "1 = off-target companies, generic boilerplate, or fabricated claims.\n"
            f"Inputs: {json.dumps(inputs, ensure_ascii=False)}\n"
            f"Outputs: {json.dumps(outputs, ensure_ascii=False)[:6000]}\n"
            'Return JSON: {"score": int, "reasoning": str}'
        )
        verdict = judge_chain.invoke([("system", "You are a strict B2B GTM quality reviewer. Return JSON."), ("human", prompt)])
        normalized = round((verdict.score - 1) / 4.0, 3)
        return {"key": "llm_icp_personalization", "score": normalized, "comment": verdict.reasoning}

    return eval_llm_personalization


def run_local_eval(
    dataset: list[dict[str, Any]] = GOLDEN_DATASET,
    *,
    target_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    evaluators: list[Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Run evaluators locally across a dataset and return per-case and summary scores."""
    target = target_fn or (
        lambda inp: run_outreach_pipeline(
            target_desc=inp["target_desc"],
            offering_desc=inp["offering_desc"],
            max_companies=inp.get("max_companies", 2),
            email_style=inp.get("email_style", "professional"),
            sender_context=inp.get("sender_context", ""),
        )
    )
    active_evaluators = evaluators or [
        eval_company_discovery,
        eval_contact_personas,
        eval_research_insights,
        eval_email_hygiene,
    ]

    cases: list[dict[str, Any]] = []
    totals: dict[str, list[float]] = {}

    for idx, item in enumerate(dataset):
        inp = item["inputs"]
        outputs = target(inp)
        scores: list[dict[str, Any]] = []
        for ev in active_evaluators:
            res = ev(inp, outputs)
            scores.append(res)
            totals.setdefault(res["key"], []).append(float(res["score"]))
        cases.append({"case_index": idx, "email_style": inp.get("email_style"), "scores": scores})

    summary = {key: round(sum(vals) / len(vals), 3) for key, vals in totals.items() if vals}
    return {"summary": summary, "cases": cases}


def ensure_langsmith_dataset(client: Client, dataset_name: str, dataset: list[dict[str, Any]]) -> None:
    """Create the golden evaluation dataset in LangSmith if it does not already exist."""
    if client.has_dataset(dataset_name=dataset_name):
        return
    client.create_dataset(
        dataset_name=dataset_name,
        description="Golden B2B outreach scenarios for SignalReach 4-agent LangGraph evaluation.",
    )
    client.create_examples(
        dataset_name=dataset_name,
        examples=[{"inputs": item["inputs"]} for item in dataset],
    )


def run_langsmith_eval(
    *,
    dataset_name: str = "signalreach-gtm-eval",
    experiment_prefix: str = "signalreach-gtm",
    include_llm_judge: bool = False,
    max_concurrency: int = 1,
) -> Any:
    """Run LangSmith evaluate() against the live pipeline and upload experiment results."""
    settings = get_settings()
    if not (settings.langsmith_api_key or os.environ.get("LANGSMITH_API_KEY")):
        raise RuntimeError(
            "LANGSMITH_API_KEY is required for --mode langsmith. Add it to .env or pass --mode local."
        )
    # Force tracing env vars when explicitly executing a LangSmith eval run.
    if settings.langsmith_api_key:
        os.environ.setdefault("LANGSMITH_API_KEY", settings.langsmith_api_key)
    os.environ.setdefault("LANGSMITH_PROJECT", settings.langsmith_project)
    os.environ["LANGSMITH_TRACING"] = "true"
    configure_langsmith(settings)

    client = Client()
    ensure_langsmith_dataset(client, dataset_name, GOLDEN_DATASET)

    evaluators: list[Callable[..., Any]] = [
        eval_company_discovery,
        eval_contact_personas,
        eval_research_insights,
        eval_email_hygiene,
    ]
    if include_llm_judge:
        evaluators.append(make_llm_judge_evaluator(settings))

    def _target(inputs: dict[str, Any]) -> dict[str, Any]:
        return run_outreach_pipeline(
            target_desc=inputs["target_desc"],
            offering_desc=inputs["offering_desc"],
            max_companies=inputs.get("max_companies", 2),
            email_style=inputs.get("email_style", "professional"),
            sender_context=inputs.get("sender_context", ""),
            settings=settings,
        )

    return evaluate(
        _target,
        data=dataset_name,
        evaluators=evaluators,
        experiment_prefix=experiment_prefix,
        max_concurrency=max_concurrency,
        client=client,
        metadata={
            "gemini_model": settings.gemini_model,
            "groq_model": settings.groq_model,
        },
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate SignalReach B2B outreach agents.")
    parser.add_argument("--mode", choices=("local", "langsmith"), default="local")
    parser.add_argument("--dataset", default="signalreach-gtm-eval")
    parser.add_argument("--prefix", default="signalreach-gtm")
    parser.add_argument("--limit", type=int, default=0, help="Optional cap on local dataset cases.")
    parser.add_argument("--llm-judge", action="store_true", help="Include LLM-as-a-judge personalization score.")
    args = parser.parse_args(argv)

    configure_logging()
    settings = get_settings()

    if args.mode == "langsmith":
        results = run_langsmith_eval(
            dataset_name=args.dataset,
            experiment_prefix=args.prefix,
            include_llm_judge=args.llm_judge,
        )
        print(f"LangSmith experiment complete: {getattr(results, 'experiment_name', results)}")
        return 0

    dataset = GOLDEN_DATASET[: args.limit] if args.limit > 0 else GOLDEN_DATASET
    evaluators: list[Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]] = [
        eval_company_discovery,
        eval_contact_personas,
        eval_research_insights,
        eval_email_hygiene,
    ]
    if args.llm_judge:
        evaluators.append(make_llm_judge_evaluator(settings))

    report = run_local_eval(dataset=dataset, evaluators=evaluators)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
