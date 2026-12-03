"""CLI entrypoint for the B2B outreach multi-agent workflow."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# Allow running `python main.py` directly from repo root without editable install.
_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from gtm_agent.config.agents_config import EMAIL_STYLES  # noqa: E402
from gtm_agent.config.settings import configure_langsmith, configure_logging  # noqa: E402
from gtm_agent.graph import run_outreach_pipeline  # noqa: E402


def _format_markdown(result: dict[str, Any]) -> str:
    lines: list[str] = ["# B2B Outreach Run Summary", ""]
    lines.append("## Target Companies")
    for comp in result.get("companies", []):
        lines.append(f"- **{comp['name']}** ({comp['website']}): {comp['why_fit']}")

    lines.extend(["", "## Research Insights"])
    for item in result.get("research_by_company", []):
        lines.append(f"### {item['name']}")
        for insight in item.get("insights", []):
            lines.append(f"- {insight}")

    lines.extend(["", "## Drafted Outreach Emails"])
    for email in result.get("emails", []):
        tag = "inferred" if email.get("email_inferred") else "verified"
        lines.extend(
            [
                f"### {email['company_name']} — {email['recipient_name']} ({email['recipient_title']})",
                f"- **To:** {email['recipient_email']} (`{tag}`)",
                f"- **Style:** {email['style']}",
                f"- **Subject:** {email['subject']}",
                "",
                email["body"],
                "",
                "---",
                "",
            ]
        )

    if result.get("errors"):
        lines.extend(["## Non-Fatal Errors", *[f"- {err}" for err in result["errors"]]])
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    preset_list = ", ".join(EMAIL_STYLES.keys())
    parser = argparse.ArgumentParser(description="Run the LangGraph B2B outreach multi-agent pipeline.")
    parser.add_argument("--target", required=True, help="Target ICP / company profile description.")
    parser.add_argument("--offering", required=True, help="Your product or service offering description.")
    parser.add_argument("--max-companies", type=int, default=3, help="Number of companies (1-10).")
    parser.add_argument(
        "--style",
        default="professional",
        help=f"Email style preset ({preset_list}) or custom style instructions.",
    )
    parser.add_argument("--sender", default="", help="Optional sender name/role/company context.")
    parser.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format.")
    parser.add_argument("--output", type=Path, default=None, help="Optional file path to save output.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging()
    configure_langsmith()
    result = run_outreach_pipeline(
        target_desc=args.target,
        offering_desc=args.offering,
        max_companies=args.max_companies,
        email_style=args.style,
        sender_context=args.sender,
    )
    rendered = (
        _format_markdown(result)
        if args.format == "markdown"
        else json.dumps(result, indent=2, ensure_ascii=False)
    )
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
