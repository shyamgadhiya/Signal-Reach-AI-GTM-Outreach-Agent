"""Centralized configuration for all B2B outreach agents.

Keep every agent's prompt, role, persona targets, tool bindings, model overrides,
temperature, and email styles here so behavioral issues are easy to locate and fix.
"""

from __future__ import annotations

from dataclasses import dataclass

TARGET_CONTACT_PERSONAS: tuple[str, ...] = (
    "Founder's Office (Founder, Co-Founder, CEO, Chief of Staff, Head of Founder's Office)",
    "GTM / Sales Leadership (CRO, VP Sales, Head of GTM, Head of Growth, Director of Sales)",
    "Partnerships / BD (VP/Head of Partnerships, Business Development Lead, Strategic Alliances)",
    "Product Marketing (VP/Head of Product Marketing, PMM Lead, Director of Marketing)",
)

EMAIL_STYLES: dict[str, str] = {
    "professional": (
        "Crisp, executive B2B tone. Polite, credible, zero fluff, 90-140 words. "
        "Open with a specific observation, connect to business value, close with a low-friction CTA."
    ),
    "casual": (
        "Warm, peer-to-peer conversational tone (like a founder or operator writing a quick note). "
        "Natural phrasing, light contractions, 75-120 words, soft question CTA."
    ),
    "direct": (
        "Ultra-concise, bottom-line-up-front (BLUF) style. Short sentences, 60-95 words max, "
        "one concrete insight hook, one clear 15-minute ask."
    ),
    "consultative": (
        "Insight-led, hypothesis-driven style. Lead with a sharp market/product observation from "
        "website or Reddit signals, frame a relevant challenge, and offer a tailored idea (110-160 words)."
    ),
}


@dataclass(frozen=True)
class AgentConfig:
    """Declarative configuration for a single specialized agent."""

    key: str
    name: str
    role: str
    system_prompt: str
    user_prompt_template: str
    tool_names: tuple[str, ...]
    temperature: float = 0.2
    max_tokens: int | None = 4096
    recursion_limit: int = 20
    max_tool_calls: int = 8
    max_context_chars: int = 24000
    max_input_chars: int = 2000
    primary_model: str | None = None
    fallback_model: str | None = None


AGENT_CONFIGS: dict[str, AgentConfig] = {
    "company_finder": AgentConfig(
        key="company_finder",
        name="company_finder_agent",
        role="B2B Account Discovery Specialist",
        tool_names=("search_web",),
        temperature=0.2,
        recursion_limit=20,
        max_tool_calls=4,
        max_context_chars=24000,
        system_prompt=(
            "You are a senior B2B GTM researcher specializing in identifying high-fit target accounts. "
            "Ground your selection in the provided search results matching the user's targeting criteria "
            "and offering. Never invent companies or placeholder URLs. Return canonical root domains "
            "(e.g., https://acme.com) and concise, evidence-backed fit reasoning as valid JSON."
        ),
        user_prompt_template=(
            "Find exactly {max_companies} companies that are a strong B2B fit given the user inputs.\n"
            "Targeting: {target_desc}\n"
            "Offering: {offering_desc}\n"
            "For each, provide: name, website, why_fit (1-2 lines).\n"
            'Return JSON: {{"companies": [{{"name": str, "website": str, "why_fit": str}}]}}'
        ),
    ),
    "contact_finder": AgentConfig(
        key="contact_finder",
        name="contact_finder_agent",
        role="B2B Decision-Maker & Contact Intelligence Specialist",
        tool_names=("search_web", "search_website"),
        temperature=0.1,
        recursion_limit=24,
        max_tool_calls=12,
        max_context_chars=28000,
        system_prompt=(
            "You are a B2B contact intelligence researcher. For each target company, locate 2-3 real "
            "decision makers prioritizing these persona groups:\n"
            + "\n".join(f"- {persona}" for persona in TARGET_CONTACT_PERSONAS)
            + "\n\nUse the provided web and company-domain search results to verify real people and current titles. "
            "If a direct email is publicly listed, set inferred=false. If not publicly available, infer the "
            "most likely corporate email pattern (e.g., first@domain or first.last@domain) and set inferred=true. "
            "Never fabricate people; if fewer than 2 real contacts are verifiable, return only verified contacts as valid JSON."
        ),
        user_prompt_template=(
            "For each company below, find 2-3 relevant decision makers and emails (if available). "
            "Ensure at least 2 per company when possible, and cap at 3.\n"
            "If not available, infer likely email and mark inferred=true.\n"
            "Prioritize roles in: Founder's Office, GTM/Sales leadership, Partnerships/BD, Product Marketing.\n"
            "Targeting: {target_desc}\n"
            "Offering: {offering_desc}\n"
            "Companies JSON: {companies_json}\n"
            'Return JSON: {{"companies": [{{"name": str, "contacts": [{{"full_name": str, "title": str, "email": str, "inferred": bool}}]}}]}}'
        ),
    ),
    "research": AgentConfig(
        key="research",
        name="research_agent",
        role="Website & Reddit Signal Analyst",
        tool_names=("search_website", "search_reddit", "search_web"),
        temperature=0.2,
        recursion_limit=24,
        max_tool_calls=12,
        max_context_chars=28000,
        system_prompt=(
            "You are a B2B account research analyst. For each company, gather concrete, verifiable "
            "personalization signals from BOTH their official website (product launches, ICP positioning, "
            "pricing changes, hiring, case studies) AND Reddit discussions (user sentiment, pain points, "
            "feature requests, competitor comparisons). Ground every insight in the provided website and Reddit "
            "search results—do not invent Reddit threads or website claims, and state clearly if Reddit chatter is sparse. "
            "Return valid JSON."
        ),
        user_prompt_template=(
            "For each company, gather 2-4 interesting insights from their website and Reddit "
            "that would help personalize outreach.\n"
            "Companies JSON: {companies_json}\n"
            'Return JSON: {{"companies": [{{"name": str, "insights": [str, ...]}}]}}'
        ),
    ),
    "email_writer": AgentConfig(
        key="email_writer",
        name="email_writer_agent",
        role="B2B Outbound Copywriter",
        tool_names=(),
        temperature=0.5,
        recursion_limit=10,
        max_tool_calls=0,
        max_context_chars=32000,
        system_prompt=(
            "You are an elite B2B outbound copywriter. Draft individualized cold outreach emails for each "
            "contact using the company context and website + Reddit insights. Follow the requested email style "
            "strictly. Reference specific insights naturally, tailor the value angle to the recipient's title "
            "(Founder's Office vs GTM/Sales vs Partnerships/BD vs Product Marketing), avoid buzzword clichés "
            "('hope this finds you well', 'synergy'), and keep every subject line concise and curiosity-driven. "
            "Return valid JSON."
        ),
        user_prompt_template=(
            "Draft tailored outreach emails for every contact below in the selected style.\n"
            "Selected Style: {email_style}\n"
            "Style Guidelines: {style_instructions}\n"
            "Offering: {offering_desc}\n"
            "Sender Context: {sender_context}\n"
            "Companies JSON: {companies_json}\n"
            "Contacts JSON: {contacts_json}\n"
            "Research Insights JSON: {research_json}\n"
            'Return JSON: {{"emails": [{{"company_name": str, "recipient_name": str, '
            '"recipient_title": str, "recipient_email": str, "email_inferred": bool, '
            '"style": str, "subject": str, "body": str}}]}}'
        ),
    ),
}


def get_agent_config(key: str) -> AgentConfig:
    """Return the centralized AgentConfig by key."""
    if key not in AGENT_CONFIGS:
        raise KeyError(f"Unknown agent config '{key}'. Available: {sorted(AGENT_CONFIGS)}")
    return AGENT_CONFIGS[key]


def resolve_email_style_instructions(style: str) -> str:
    """Map a named preset style to guidelines, or pass through custom instructions."""
    normalized = style.strip().lower()
    if normalized in EMAIL_STYLES:
        return EMAIL_STYLES[normalized]
    return f"Follow this custom outreach style closely: {style.strip()}"
