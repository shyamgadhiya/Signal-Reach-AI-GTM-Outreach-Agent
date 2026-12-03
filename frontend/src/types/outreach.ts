export interface Company {
  name: string;
  website: string;
  why_fit: string;
}

export interface Contact {
  full_name: string;
  title: string;
  email: string;
  inferred: boolean;
}

export interface CompanyContacts {
  name: string;
  contacts: Contact[];
}

export interface CompanyResearch {
  name: string;
  insights: string[];
}

export interface EmailDraft {
  company_name: string;
  recipient_name: string;
  recipient_title: string;
  recipient_email: string;
  email_inferred: boolean;
  style: string;
  subject: string;
  body: string;
}

export interface OutreachRunRequest {
  target_desc: string;
  offering_desc: string;
  max_companies: number;
  email_style: string;
  sender_context: string;
}

export interface OutreachRunResponse {
  companies: Company[];
  contacts_by_company: CompanyContacts[];
  research_by_company: CompanyResearch[];
  emails: EmailDraft[];
  errors: string[];
}

export interface HealthResponse {
  status: string;
  google_configured: boolean;
  groq_configured: boolean;
  exa_configured: boolean;
  tavily_configured: boolean;
  gemini_model: string;
  groq_model: string;
  langsmith_enabled?: boolean;
}

export interface AgentSummary {
  key: string;
  name: string;
  role: string;
  tool_names: string[];
  temperature: number;
}

export interface OptionsResponse {
  email_styles: Record<string, string>;
  target_personas: string[];
  agents: AgentSummary[];
}

export type AgentKey = "company_finder" | "contact_finder" | "research" | "email_writer";
export type StepStatus = "idle" | "running" | "done" | "error";

export type AgentStepStatuses = Record<AgentKey, StepStatus>;

export interface StreamEvent {
  type:
    | "pipeline_started"
    | "agent_started"
    | "agent_completed"
    | "agent_failed"
    | "log"
    | "pipeline_completed"
    | "pipeline_error";
  ts?: number;
  agent?: AgentKey | string;
  progress?: number;
  message?: string;
  stage?: string;
  provider?: string;
  level?: "info" | "warn" | "error";
  status?: number;
  detail?: string;
  data?: Partial<OutreachRunResponse>;
}

export interface TelemetryEntry {
  id: string;
  timestamp: string;
  source: string;
  provider?: string;
  level: "info" | "warn" | "error";
  message: string;
}
