import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { CampaignForm } from "./components/CampaignForm";
import { HeaderBar } from "./components/HeaderBar";
import { PipelineStepper } from "./components/PipelineStepper";
import { ResultsWorkspace, type WorkspaceTab } from "./components/ResultsWorkspace";
import { SidebarNav, type NavSection } from "./components/SidebarNav";
import { API_BASE, ApiError, gtmApi } from "./lib/api";
import type {
  AgentKey,
  AgentStepStatuses,
  Company,
  CompanyContacts,
  CompanyResearch,
  EmailDraft,
  HealthResponse,
  OptionsResponse,
  StreamEvent,
  TelemetryEntry,
} from "./types/outreach";

const INITIAL_STATUSES: AgentStepStatuses = {
  company_finder: "idle",
  contact_finder: "idle",
  research: "idle",
  email_writer: "idle",
};

function formatClock(tsSeconds?: number): string {
  const date = tsSeconds ? new Date(tsSeconds * 1000) : new Date();
  return date.toLocaleTimeString([], {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [checkingHealth, setCheckingHealth] = useState(false);
  const [options, setOptions] = useState<OptionsResponse | null>(null);

  const [navSection, setNavSection] = useState<NavSection>("home");
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("companies");

  const [targetDesc, setTargetDesc] = useState("");
  const [offeringDesc, setOfferingDesc] = useState("");
  const [maxCompanies, setMaxCompanies] = useState(3);
  const [emailStyle, setEmailStyle] = useState("professional");
  const [senderContext, setSenderContext] = useState("");

  const [companies, setCompanies] = useState<Company[]>([]);
  const [contacts, setContacts] = useState<CompanyContacts[]>([]);
  const [research, setResearch] = useState<CompanyResearch[]>([]);
  const [emails, setEmails] = useState<EmailDraft[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const [statuses, setStatuses] = useState<AgentStepStatuses>(INITIAL_STATUSES);
  const [progress, setProgress] = useState(0);
  const [activeMessage, setActiveMessage] = useState("Idle — ready to run outreach pipeline.");
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [logs, setLogs] = useState<TelemetryEntry[]>([]);

  const abortRef = useRef<AbortController | null>(null);
  const busy = Object.values(statuses).some((s) => s === "running");

  useEffect(() => {
    if (!busy) return;
    const started = performance.now();
    const interval = window.setInterval(() => {
      setElapsedSeconds((performance.now() - started) / 1000);
    }, 100);
    return () => window.clearInterval(interval);
  }, [busy]);

  const appendLog = useCallback(
    (entry: Omit<TelemetryEntry, "id" | "timestamp">, ts?: number) => {
      setLogs((prev) => [
        ...prev.slice(-80),
        {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          timestamp: formatClock(ts),
          ...entry,
        },
      ]);
    },
    []
  );

  const loadMetadata = useCallback(async () => {
    setCheckingHealth(true);
    setHealthError(null);
    try {
      const [h, opts] = await Promise.all([gtmApi.getHealth(), gtmApi.getOptions()]);
      setHealth(h);
      setOptions(opts);
    } catch (err) {
      setHealth(null);
      setHealthError(err instanceof Error ? err.message : "Failed to reach FastAPI backend.");
    } finally {
      setCheckingHealth(false);
    }
  }, []);

  useEffect(() => {
    void loadMetadata();
  }, [loadMetadata]);

  function handleSelectNav(section: NavSection) {
    setNavSection(section);
    if (section !== "home") {
      setActiveTab(section);
    }
  }

  function handleChangeTab(tab: WorkspaceTab) {
    setActiveTab(tab);
    if (navSection !== "home") {
      setNavSection(tab);
    }
  }

  function formatApiError(err: unknown): string {
    if (err instanceof ApiError) {
      if (err.status === 429) {
        return `${err.message} Retry after ${err.retryAfter ?? 5}s.`;
      }
      if (err.status === 400) {
        return `Guardrail blocked request: ${err.message}`;
      }
      if (err.status === 503) {
        return `Provider configuration error: ${err.message}`;
      }
      return err.message;
    }
    return err instanceof Error ? err.message : "Unexpected error calling backend.";
  }

  function handleStreamEvent(event: StreamEvent) {
    if (typeof event.progress === "number") {
      setProgress(event.progress);
    }
    if (event.message && event.type !== "log") {
      setActiveMessage(event.message);
    }

    const agent = event.agent as AgentKey | undefined;

    if (event.type === "pipeline_started") {
      appendLog(
        { source: "langgraph", level: "info", message: event.message ?? "Pipeline started" },
        event.ts
      );
      return;
    }

    if (event.type === "agent_started" && agent) {
      setStatuses((prev) => ({ ...prev, [agent]: "running" }));
      appendLog(
        { source: agent, level: "info", message: event.message ?? `Started ${agent}` },
        event.ts
      );
      return;
    }

    if (event.type === "agent_completed" && agent) {
      setStatuses((prev) => ({ ...prev, [agent]: "done" }));
      if (event.data?.companies) setCompanies(event.data.companies);
      if (event.data?.contacts_by_company) setContacts(event.data.contacts_by_company);
      if (event.data?.research_by_company) setResearch(event.data.research_by_company);
      if (event.data?.emails) {
        setEmails(event.data.emails);
        if (event.data.emails.length > 0) setActiveTab("emails");
      }
      appendLog(
        { source: agent, level: "info", message: event.message ?? `Completed ${agent}` },
        event.ts
      );
      return;
    }

    if (event.type === "agent_failed" && agent) {
      setStatuses((prev) => ({ ...prev, [agent]: "error" }));
      appendLog(
        { source: agent, level: "error", message: event.message ?? `${agent} failed` },
        event.ts
      );
      return;
    }

    if (event.type === "log") {
      appendLog(
        {
          source: event.agent || event.stage || "system",
          provider: event.provider,
          level: event.level ?? "info",
          message: event.message ?? "",
        },
        event.ts
      );
      return;
    }

    if (event.type === "pipeline_completed") {
      if (event.data?.companies) setCompanies(event.data.companies);
      if (event.data?.contacts_by_company) setContacts(event.data.contacts_by_company);
      if (event.data?.research_by_company) setResearch(event.data.research_by_company);
      if (event.data?.emails) setEmails(event.data.emails);
      if (event.data?.errors) setWarnings(event.data.errors);
      setProgress(100);
      appendLog(
        { source: "langgraph", level: "info", message: event.message ?? "Workflow complete" },
        event.ts
      );
      return;
    }

    if (event.type === "pipeline_error") {
      const msg = event.detail ?? "Pipeline execution failed.";
      setErrorBanner(msg);
      setStatuses((prev) => ({
        company_finder: prev.company_finder === "running" ? "error" : prev.company_finder,
        contact_finder: prev.contact_finder === "running" ? "error" : prev.contact_finder,
        research: prev.research === "running" ? "error" : prev.research,
        email_writer: prev.email_writer === "running" ? "error" : prev.email_writer,
      }));
      appendLog({ source: "guardrail", level: "error", message: msg }, event.ts);
    }
  }

  async function executeStream(target: string, offering: string, sender: string) {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setErrorBanner(null);
    setWarnings([]);
    setLogs([]);
    setCompanies([]);
    setContacts([]);
    setResearch([]);
    setEmails([]);
    setActiveTab("companies");
    setElapsedSeconds(0);
    setProgress(4);
    setActiveMessage("Connecting to live LangGraph agent stream...");
    setStatuses({
      company_finder: "running",
      contact_finder: "idle",
      research: "idle",
      email_writer: "idle",
    });

    try {
      await gtmApi.streamFullPipeline(
        {
          target_desc: target.trim(),
          offering_desc: offering.trim(),
          max_companies: maxCompanies,
          email_style: emailStyle.trim() || "professional",
          sender_context: sender.trim(),
        },
        handleStreamEvent,
        controller.signal
      );
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setActiveMessage("Run cancelled by user.");
        setStatuses((prev) => ({
          company_finder: prev.company_finder === "running" ? "idle" : prev.company_finder,
          contact_finder: prev.contact_finder === "running" ? "idle" : prev.contact_finder,
          research: prev.research === "running" ? "idle" : prev.research,
          email_writer: prev.email_writer === "running" ? "idle" : prev.email_writer,
        }));
        appendLog({ source: "ui", level: "warn", message: "Stream cancelled by user" });
        return;
      }
      const msg = formatApiError(err);
      setErrorBanner(msg);
      setActiveMessage(msg);
      setStatuses({ ...INITIAL_STATUSES, company_finder: "error" });
      appendLog({ source: "api", level: "error", message: msg });
    } finally {
      abortRef.current = null;
    }
  }

  function handleRunStreamPipeline() {
    void executeStream(targetDesc, offeringDesc, senderContext);
  }

  function handleLoadSampleAndRun() {
    const sampleTarget =
      "Series A-B B2B SaaS startups in marketing analytics or developer tools with active PLG motion";
    const sampleOffering =
      "AI outbound engine that researches product signals + Reddit feedback to book qualified demos with GTM leaders";
    const sampleSender = "Alex Rivera, Co-founder at SignalFlow (alex@signalflow.ai)";
    setTargetDesc(sampleTarget);
    setOfferingDesc(sampleOffering);
    setSenderContext(sampleSender);
    setMaxCompanies(3);
    void executeStream(sampleTarget, sampleOffering, sampleSender);
  }

  function handleCancelRun() {
    abortRef.current?.abort();
  }

  async function handleRunCompanyStep() {
    setErrorBanner(null);
    setWarnings([]);
    setContacts([]);
    setResearch([]);
    setEmails([]);
    setActiveTab("companies");
    setElapsedSeconds(0);
    setProgress(15);
    setActiveMessage("Running company_finder_agent...");
    setStatuses({ ...INITIAL_STATUSES, company_finder: "running" });
    appendLog({
      source: "company_finder",
      level: "info",
      message: "Started standalone company discovery",
    });

    try {
      const res = await gtmApi.findCompanies({
        target_desc: targetDesc.trim(),
        offering_desc: offeringDesc.trim(),
        max_companies: maxCompanies,
      });
      setCompanies(res.companies);
      setProgress(35);
      setActiveMessage(
        `Discovered ${res.companies.length} companies. Ready for Contacts + Research.`
      );
      setStatuses({ ...INITIAL_STATUSES, company_finder: "done" });
      appendLog({
        source: "company_finder",
        level: "info",
        message: `Found ${res.companies.length} target accounts`,
      });
    } catch (err) {
      const msg = formatApiError(err);
      setErrorBanner(msg);
      setActiveMessage(msg);
      setStatuses({ ...INITIAL_STATUSES, company_finder: "error" });
      appendLog({ source: "company_finder", level: "error", message: msg });
    }
  }

  async function handleRunEnrichment() {
    if (companies.length === 0) return;
    setErrorBanner(null);
    setWarnings([]);
    setProgress(45);
    setActiveMessage("Running contact_finder and research_agent in parallel...");
    setStatuses((prev) => ({
      ...prev,
      contact_finder: "running",
      research: "running",
    }));
    appendLog({
      source: "langgraph",
      level: "info",
      message: `Parallel enrichment started for ${companies.length} companies`,
    });

    const [contactsOutcome, researchOutcome] = await Promise.allSettled([
      gtmApi.findContacts({
        companies,
        target_desc: targetDesc.trim() || "B2B SaaS",
        offering_desc: offeringDesc.trim() || "GTM solution",
      }),
      gtmApi.runResearch({ companies }),
    ]);

    const stepWarnings: string[] = [];

    if (contactsOutcome.status === "fulfilled") {
      setContacts(contactsOutcome.value.companies);
      setStatuses((prev) => ({ ...prev, contact_finder: "done" }));
      appendLog({ source: "contact_finder", level: "info", message: "Decision makers ready" });
    } else {
      const msg = formatApiError(contactsOutcome.reason);
      stepWarnings.push(`contact_finder: ${msg}`);
      setStatuses((prev) => ({ ...prev, contact_finder: "error" }));
      appendLog({ source: "contact_finder", level: "error", message: msg });
    }

    if (researchOutcome.status === "fulfilled") {
      setResearch(researchOutcome.value.companies);
      setStatuses((prev) => ({ ...prev, research: "done" }));
      appendLog({
        source: "research_agent",
        level: "info",
        message: "Website + Reddit insights ready",
      });
    } else {
      const msg = formatApiError(researchOutcome.reason);
      stepWarnings.push(`research: ${msg}`);
      setStatuses((prev) => ({ ...prev, research: "error" }));
      appendLog({ source: "research_agent", level: "error", message: msg });
    }

    setProgress(78);
    setActiveMessage("Enrichment finished. Ready to draft or re-draft emails.");
    setWarnings(stepWarnings);
  }

  async function handleRunEmailWriter() {
    if (companies.length === 0 || contacts.length === 0) return;
    setErrorBanner(null);
    setProgress(86);
    setActiveMessage(`Drafting tailored emails in '${emailStyle || "professional"}' style...`);
    setStatuses((prev) => ({ ...prev, email_writer: "running" }));
    appendLog({
      source: "email_writer",
      level: "info",
      message: `Drafting personalized emails (${emailStyle || "professional"} style)`,
    });

    try {
      const res = await gtmApi.draftEmails({
        companies,
        contacts,
        research,
        offering_desc: offeringDesc.trim() || "GTM solution",
        email_style: emailStyle.trim() || "professional",
        sender_context: senderContext.trim(),
      });
      setEmails(res.emails);
      setActiveTab("emails");
      setProgress(100);
      setActiveMessage(`Completed — ${res.emails.length} personalized drafts ready.`);
      setStatuses((prev) => ({ ...prev, email_writer: "done" }));
      appendLog({
        source: "email_writer",
        level: "info",
        message: `Generated ${res.emails.length} drafts`,
      });
    } catch (err) {
      const msg = formatApiError(err);
      setErrorBanner(msg);
      setActiveMessage(msg);
      setStatuses((prev) => ({ ...prev, email_writer: "error" }));
      appendLog({ source: "email_writer", level: "error", message: msg });
    }
  }

  function handleRemoveCompany(website: string) {
    setCompanies((prev) => prev.filter((c) => c.website !== website));
  }

  function handleUpdateEmail(
    index: number,
    patch: Partial<Pick<EmailDraft, "subject" | "body">>
  ) {
    setEmails((prev) =>
      prev.map((draft, idx) => (idx === index ? { ...draft, ...patch } : draft))
    );
  }

  const totalContacts = contacts.reduce((acc, item) => acc + item.contacts.length, 0);
  const totalInsights = research.reduce((acc, item) => acc + item.insights.length, 0);
  const canRunPipeline = targetDesc.trim().length >= 3 && offeringDesc.trim().length >= 3;

  return (
    <div className="min-h-screen overflow-x-hidden bg-[#f6f7f9] text-[#111318]">
      <HeaderBar
        health={health}
        healthError={healthError}
        checkingHealth={checkingHealth}
        agents={options?.agents ?? []}
        onRefreshHealth={() => void loadMetadata()}
      />

      <main className="mx-auto max-w-[1440px] px-4 py-5 sm:px-6">
        {(errorBanner || warnings.length > 0 || healthError) && (
          <div className="mb-4 space-y-2">
            {healthError && (
              <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <div className="min-w-0 space-y-1">
                  <div>
                    Backend unreachable at{" "}
                    <code className="font-mono">{API_BASE ? `${API_BASE}/health` : "/health"}</code>.
                  </div>
                  <div className="text-[11px] text-amber-700">
                    If deployed on Vercel + Render: verify <code className="font-mono">VITE_API_BASE_URL</code>{" "}
                    is your HTTPS Render URL (and redeployed on Vercel), confirm Render CORS allows this origin,
                    or click Sync if Render free tier is waking from cold start.
                  </div>
                </div>
              </div>
            )}
            {errorBanner && (
              <div className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span className="min-w-0 break-words">{errorBanner}</span>
              </div>
            )}
            {warnings.map((w, i) => (
              <div
                key={i}
                className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800"
              >
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span className="min-w-0 break-words">{w}</span>
              </div>
            ))}
          </div>
        )}

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[190px_330px_minmax(0,1fr)] xl:grid-cols-[205px_350px_minmax(0,1fr)]">
          {/* Left Slim Rail */}
          <div className="min-w-0">
            <SidebarNav
              activeSection={navSection}
              counts={{
                companies: companies.length,
                contacts: totalContacts,
                insights: totalInsights,
                emails: emails.length,
              }}
              onSelect={handleSelectNav}
            />
          </div>

          {/* Center-Left Brief Card */}
          <div className="min-w-0">
            <CampaignForm
              options={options}
              targetDesc={targetDesc}
              offeringDesc={offeringDesc}
              maxCompanies={maxCompanies}
              emailStyle={emailStyle}
              senderContext={senderContext}
              busy={busy}
              onChangeTarget={setTargetDesc}
              onChangeOffering={setOfferingDesc}
              onChangeMaxCompanies={setMaxCompanies}
              onChangeEmailStyle={setEmailStyle}
              onChangeSenderContext={setSenderContext}
              onRunStreamPipeline={handleRunStreamPipeline}
              onRunCompanyStep={() => void handleRunCompanyStep()}
              onCancelRun={handleCancelRun}
            />
          </div>

          {/* Right Spacious Workspace */}
          <div className="min-w-0 space-y-5">
            <ResultsWorkspace
              activeTab={activeTab}
              onChangeTab={handleChangeTab}
              companies={companies}
              contacts={contacts}
              research={research}
              emails={emails}
              canRunPipeline={canRunPipeline}
              busy={busy}
              onRunPipeline={handleRunStreamPipeline}
              onLoadSampleAndRun={handleLoadSampleAndRun}
              onRemoveCompany={handleRemoveCompany}
              onUpdateEmail={handleUpdateEmail}
            />

            {(navSection === "home" || busy || logs.length > 0) && (
              <PipelineStepper
                statuses={statuses}
                progress={progress}
                activeMessage={activeMessage}
                elapsedSeconds={elapsedSeconds}
                logs={logs}
                companyCount={companies.length}
                contactCount={totalContacts}
                insightCount={totalInsights}
                emailCount={emails.length}
                busy={busy}
                onRunEnrichment={() => void handleRunEnrichment()}
                onRunEmailWriter={() => void handleRunEmailWriter()}
              />
            )}
          </div>
        </div>
      </main>
    </div>
  );
}

export default App;
