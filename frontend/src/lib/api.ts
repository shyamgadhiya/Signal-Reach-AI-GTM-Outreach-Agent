import type {
  Company,
  CompanyContacts,
  CompanyResearch,
  EmailDraft,
  HealthResponse,
  OptionsResponse,
  OutreachRunRequest,
  OutreachRunResponse,
  StreamEvent,
} from "../types/outreach";

function normalizeApiBase(raw: string | undefined): string {
  const trimmed = (raw ?? "").trim().replace(/\/+$/, "");
  if (!trimmed) return "";
  if (trimmed.startsWith("http://") || trimmed.startsWith("https://") || trimmed.startsWith("/")) {
    return trimmed;
  }
  return `https://${trimmed}`;
}

export const API_BASE = normalizeApiBase(import.meta.env.VITE_API_BASE_URL);

export class ApiError extends Error {
  status: number;
  retryAfter?: number;

  constructor(message: string, status: number, retryAfter?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  const retryHeader = response.headers.get("retry-after");
  const retryAfter = retryHeader ? Number.parseInt(retryHeader, 10) : undefined;
  let detail = `Request failed (${response.status})`;
  try {
    const errBody = await response.json();
    if (typeof errBody?.detail === "string") {
      detail = errBody.detail;
    }
  } catch {
    // Ignore non-JSON error body.
  }
  return new ApiError(detail, response.status, Number.isFinite(retryAfter) ? retryAfter : undefined);
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {};
  if (init?.body) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...headers,
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    throw new ApiError(
      API_BASE
        ? `Expected JSON from ${API_BASE}${path}, received '${contentType || "unknown"}'.`
        : "VITE_API_BASE_URL is not configured for production. Set it in Vercel Environment Variables to your Render API URL.",
      502
    );
  }

  return (await response.json()) as T;
}

export const gtmApi = {
  getHealth: () => requestJson<HealthResponse>("/health"),
  getOptions: () => requestJson<OptionsResponse>("/api/v1/options"),

  runFullPipeline: (payload: OutreachRunRequest) =>
    requestJson<OutreachRunResponse>("/api/v1/outreach/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  async streamFullPipeline(
    payload: OutreachRunRequest,
    onEvent: (event: StreamEvent) => void,
    signal?: AbortSignal
  ): Promise<void> {
    const response = await fetch(`${API_BASE}/api/v1/outreach/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(payload),
      signal,
    });

    if (!response.ok) {
      throw await parseErrorResponse(response);
    }
    if (!response.body) {
      throw new ApiError("Streaming response body missing from backend.", 500);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";

      for (const frame of frames) {
        const dataLines = frame
          .split("\n")
          .filter((line) => line.startsWith("data:"))
          .map((line) => line.slice(5).trim());
        if (dataLines.length === 0) continue;

        const rawJson = dataLines.join("\n");
        try {
          const parsed = JSON.parse(rawJson) as StreamEvent;
          onEvent(parsed);
        } catch {
          // Skip malformed keepalive/partial lines.
        }
      }
    }
  },

  findCompanies: (payload: {
    target_desc: string;
    offering_desc: string;
    max_companies: number;
  }) =>
    requestJson<{ companies: Company[] }>("/api/v1/agents/companies", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  findContacts: (payload: {
    companies: Company[];
    target_desc: string;
    offering_desc: string;
  }) =>
    requestJson<{ companies: CompanyContacts[] }>("/api/v1/agents/contacts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runResearch: (payload: { companies: Company[] }) =>
    requestJson<{ companies: CompanyResearch[] }>("/api/v1/agents/research", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  draftEmails: (payload: {
    companies: Company[];
    contacts: CompanyContacts[];
    research: CompanyResearch[];
    offering_desc: string;
    email_style: string;
    sender_context: string;
  }) =>
    requestJson<{ emails: EmailDraft[] }>("/api/v1/agents/emails", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
