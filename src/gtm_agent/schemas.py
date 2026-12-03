"""Pydantic I/O contracts and LangGraph shared state definitions."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from pydantic import BaseModel, Field


class Company(BaseModel):
    """Discovered B2B target company."""

    name: str = Field(description="Official company name.")
    website: str = Field(description="Canonical company website URL.")
    why_fit: str = Field(description="1-2 line rationale explaining why the company fits the target & offering.")


class CompanyList(BaseModel):
    """Structured output schema for company_finder_agent."""

    companies: list[Company] = Field(default_factory=list)


class Contact(BaseModel):
    """Target decision maker at a discovered company."""

    full_name: str = Field(description="Full name of the contact.")
    title: str = Field(description="Current role/title (Founder's Office, GTM/Sales, Partnerships/BD, or Product Marketing).")
    email: str = Field(description="Verified or inferred corporate email address.")
    inferred: bool = Field(
        default=False,
        description="True when email is inferred from corporate pattern rather than directly observed.",
    )


class CompanyContacts(BaseModel):
    """Contacts grouped under a single target company."""

    name: str = Field(description="Company name matching the discovered company.")
    contacts: list[Contact] = Field(default_factory=list)


class CompanyContactsList(BaseModel):
    """Structured output schema for contact_finder_agent."""

    companies: list[CompanyContacts] = Field(default_factory=list)


class CompanyResearch(BaseModel):
    """Website and Reddit personalization insights for a company."""

    name: str = Field(description="Company name matching the discovered company.")
    insights: list[str] = Field(
        default_factory=list,
        description="2-4 actionable insights gathered from the company's website and Reddit.",
    )


class CompanyResearchList(BaseModel):
    """Structured output schema for research_agent."""

    companies: list[CompanyResearch] = Field(default_factory=list)


class EmailDraft(BaseModel):
    """Tailored B2B outreach email draft."""

    company_name: str
    recipient_name: str
    recipient_title: str
    recipient_email: str
    email_inferred: bool = False
    style: str
    subject: str
    body: str


class EmailDraftList(BaseModel):
    """Structured output schema for email_writer_agent."""

    emails: list[EmailDraft] = Field(default_factory=list)


class OutreachRunRequest(BaseModel):
    """Request payload for running the full 4-agent B2B outreach pipeline."""

    target_desc: str = Field(min_length=3, description="Target ICP or company profile description.")
    offering_desc: str = Field(min_length=3, description="Product or service offering description.")
    max_companies: int = Field(default=3, ge=1, le=10, description="Number of target companies (1-10).")
    email_style: str = Field(default="professional", description="Preset style key or custom tone guidance.")
    sender_context: str = Field(default="", description="Optional sender name, role, and company context.")


class OutreachRunResponse(BaseModel):
    """Response payload returned by the full outreach workflow."""

    companies: list[Company] = Field(default_factory=list)
    contacts_by_company: list[CompanyContacts] = Field(default_factory=list)
    research_by_company: list[CompanyResearch] = Field(default_factory=list)
    emails: list[EmailDraft] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class CompanyFinderRequest(BaseModel):
    """Request payload for standalone company discovery."""

    target_desc: str = Field(min_length=3)
    offering_desc: str = Field(min_length=3)
    max_companies: int = Field(default=3, ge=1, le=10)


class ContactFinderRequest(BaseModel):
    """Request payload for standalone contact discovery."""

    companies: list[Company] = Field(min_length=1)
    target_desc: str = Field(min_length=3)
    offering_desc: str = Field(min_length=3)


class ResearchRequest(BaseModel):
    """Request payload for standalone website + Reddit research."""

    companies: list[Company] = Field(min_length=1)


class EmailWriterRequest(BaseModel):
    """Request payload for standalone email drafting."""

    companies: list[Company] = Field(min_length=1)
    contacts: list[CompanyContacts] = Field(min_length=1)
    research: list[CompanyResearch] = Field(default_factory=list)
    offering_desc: str = Field(min_length=3)
    email_style: str = Field(default="professional")
    sender_context: str = Field(default="")


class HealthResponse(BaseModel):
    """Backend readiness status without exposing secret values."""

    status: str
    google_configured: bool
    groq_configured: bool
    exa_configured: bool
    tavily_configured: bool
    gemini_model: str
    groq_model: str
    langsmith_enabled: bool = False


class AgentSummary(BaseModel):
    """Public metadata for a configured agent (safe for UI/debug inspection)."""

    key: str
    name: str
    role: str
    tool_names: list[str]
    temperature: float


class OptionsResponse(BaseModel):
    """Configuration options consumed by a frontend UI."""

    email_styles: dict[str, str]
    target_personas: list[str]
    agents: list[AgentSummary]


class OutreachState(TypedDict):
    """Shared LangGraph workflow state across all 4 outreach agents."""

    target_desc: str
    offering_desc: str
    max_companies: int
    email_style: str
    sender_context: str
    companies: list[dict[str, str]]
    contacts_by_company: list[dict[str, Any]]
    research_by_company: list[dict[str, Any]]
    emails: list[dict[str, Any]]
    # Reducer allows parallel contact_finder and research branches to report errors safely.
    errors: Annotated[list[str], operator.add]
