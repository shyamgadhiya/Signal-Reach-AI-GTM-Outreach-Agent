"""Tests for LangSmith tracing config and outreach evaluation suite."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Any

from langsmith.evaluation._runner import _resolve_evaluators
from langsmith.schemas import Example, Run

from evals.run_eval import (
    GOLDEN_DATASET,
    eval_company_discovery,
    eval_contact_personas,
    eval_email_hygiene,
    eval_research_insights,
    run_local_eval,
)
from gtm_agent.config.settings import Settings, configure_langsmith


def test_configure_langsmith_syncs_env_only_when_enabled(monkeypatch: Any) -> None:
    for var in ("LANGSMITH_TRACING", "LANGSMITH_API_KEY", "LANGSMITH_PROJECT"):
        monkeypatch.delenv(var, raising=False)

    disabled = Settings(_env_file=None, langsmith_tracing=False, langsmith_api_key="ls-key")
    assert configure_langsmith(disabled) is False
    assert "LANGSMITH_TRACING" not in os.environ

    missing_key = Settings(_env_file=None, langsmith_tracing=True, langsmith_api_key=None)
    assert configure_langsmith(missing_key) is False
    assert "LANGSMITH_TRACING" not in os.environ

    enabled = Settings(
        _env_file=None,
        langsmith_tracing=True,
        langsmith_api_key="ls-test-123",
        langsmith_project="signalreach-test",
    )
    assert configure_langsmith(enabled) is True
    assert os.environ["LANGSMITH_TRACING"] == "true"
    assert os.environ["LANGSMITH_API_KEY"] == "ls-test-123"
    assert os.environ["LANGSMITH_PROJECT"] == "signalreach-test"


def test_deterministic_evaluators_score_good_and_bad_outputs() -> None:
    inputs = {
        "target_desc": "B2B SaaS",
        "offering_desc": "GTM engine",
        "max_companies": 2,
        "email_style": "direct",
    }
    good_outputs = {
        "companies": [
            {"name": "Acme", "website": "https://acme.io", "why_fit": "Strong B2B PLG fit."}
        ],
        "contacts_by_company": [
            {
                "name": "Acme",
                "contacts": [
                    {
                        "full_name": "Maya Lin",
                        "title": "Head of GTM",
                        "email": "maya@acme.io",
                        "inferred": False,
                    }
                ],
            }
        ],
        "research_by_company": [
            {
                "name": "Acme",
                "insights": [
                    "Website launched self-serve enterprise tier.",
                    "r/SaaS users highlighted onboarding speed.",
                ],
            }
        ],
        "emails": [
            {
                "company_name": "Acme",
                "recipient_name": "Maya Lin",
                "recipient_title": "Head of GTM",
                "recipient_email": "maya@acme.io",
                "email_inferred": False,
                "style": "direct",
                "subject": "Enterprise self-serve + onboarding",
                "body": " ".join(["word"] * 50),
            }
        ],
    }

    assert eval_company_discovery(inputs, good_outputs)["score"] == 1.0
    assert eval_contact_personas(inputs, good_outputs)["score"] == 1.0
    assert eval_research_insights(inputs, good_outputs)["score"] == 1.0
    assert eval_email_hygiene(inputs, good_outputs)["score"] == 1.0

    bad_outputs = {
        "companies": [{"name": "Bad", "website": "ftp://bad", "why_fit": "ok"}],
        "contacts_by_company": [{"name": "Bad", "contacts": [{"full_name": "X", "title": "Chef", "email": "nope"}]}],
        "research_by_company": [{"name": "Bad", "insights": ["only one"]}],
        "emails": [{"subject": "Hi [Name]", "body": "Hope this finds you well!"}],
    }
    assert eval_company_discovery(inputs, bad_outputs)["score"] == 0.0
    assert eval_contact_personas(inputs, bad_outputs)["score"] == 0.0
    assert eval_research_insights(inputs, bad_outputs)["score"] == 0.0
    assert eval_email_hygiene(inputs, bad_outputs)["score"] == 0.0


def test_evaluators_are_compatible_with_langsmith_runner_and_local_eval() -> None:
    evaluators = [
        eval_company_discovery,
        eval_contact_personas,
        eval_research_insights,
        eval_email_hygiene,
    ]
    resolved = _resolve_evaluators(evaluators)
    assert len(resolved) == 4

    sample_inputs = GOLDEN_DATASET[0]["inputs"]
    sample_outputs = {
        "companies": [{"name": "Acme", "website": "https://acme.io", "why_fit": "Strong analytics SaaS fit."}],
        "contacts_by_company": [
            {
                "name": "Acme",
                "contacts": [
                    {"full_name": "Alex", "title": "VP Sales", "email": "alex@acme.io", "inferred": True}
                ],
            }
        ],
        "research_by_company": [
            {"name": "Acme", "insights": ["Website pricing update", "Reddit r/marketing thread"]}
        ],
        "emails": [
            {
                "subject": "Attribution + r/marketing signal",
                "body": " ".join(["signal"] * 55),
            }
        ],
    }

    run_id = uuid.uuid4()
    dataset_id = uuid.uuid4()
    example = Example(id=uuid.uuid4(), dataset_id=dataset_id, inputs=sample_inputs)
    run = Run(
        id=run_id,
        name="target",
        run_type="chain",
        start_time=datetime.now(timezone.utc),
        inputs=sample_inputs,
        outputs=sample_outputs,
        trace_id=run_id,
    )
    for ev in resolved:
        result = ev.evaluate_run(run, example)
        assert result.score == 1.0

    report = run_local_eval(dataset=GOLDEN_DATASET[:2], target_fn=lambda _: sample_outputs)
    assert len(report["cases"]) == 2
    assert report["summary"]["company_discovery"] == 1.0
    assert report["summary"]["email_hygiene"] == 1.0
