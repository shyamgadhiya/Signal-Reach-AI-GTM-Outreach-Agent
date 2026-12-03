import { useEffect, useState } from "react";
import {
  Building2,
  Crosshair,
  Download,
  ExternalLink,
  Globe,
  Mail,
  MessageSquareText,
  Play,
  Send,
  Trash2,
  Users,
} from "lucide-react";
import { cn } from "../lib/utils";
import type {
  Company,
  CompanyContacts,
  CompanyResearch,
  EmailDraft,
} from "../types/outreach";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { CopyButton } from "./ui/copy-button";
import { SpotlightCard } from "./ui/spotlight-card";
import { AnimatedTabs, type TabItem } from "./ui/tabs";

export type WorkspaceTab = "companies" | "contacts" | "insights" | "emails";

interface ResultsWorkspaceProps {
  activeTab: WorkspaceTab;
  onChangeTab: (tab: WorkspaceTab) => void;
  companies: Company[];
  contacts: CompanyContacts[];
  research: CompanyResearch[];
  emails: EmailDraft[];
  canRunPipeline: boolean;
  busy: boolean;
  onRunPipeline: () => void;
  onLoadSampleAndRun: () => void;
  onRemoveCompany: (website: string) => void;
  onUpdateEmail: (index: number, patch: Partial<Pick<EmailDraft, "subject" | "body">>) => void;
}

function getHostname(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function downloadFile(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

function formatMarkdownExport(
  companies: Company[],
  research: CompanyResearch[],
  emails: EmailDraft[]
): string {
  const lines: string[] = ["# B2B Outreach Export", "", "## Companies"];
  for (const c of companies) {
    lines.push(`- **${c.name}** (${c.website}): ${c.why_fit}`);
  }
  lines.push("", "## Website & Reddit Insights");
  for (const r of research) {
    lines.push(`### ${r.name}`);
    for (const insight of r.insights) lines.push(`- ${insight}`);
  }
  lines.push("", "## Drafted Outreach Emails");
  for (const e of emails) {
    lines.push(
      `### ${e.company_name} — ${e.recipient_name} (${e.recipient_title})`,
      `- To: ${e.recipient_email} (${e.email_inferred ? "inferred" : "verified"})`,
      `- Style: ${e.style}`,
      `- Subject: ${e.subject}`,
      "",
      e.body,
      "",
      "---",
      ""
    );
  }
  return lines.join("\n");
}

export function ResultsWorkspace({
  activeTab,
  onChangeTab,
  companies,
  contacts,
  research,
  emails,
  canRunPipeline,
  busy,
  onRunPipeline,
  onLoadSampleAndRun,
  onRemoveCompany,
  onUpdateEmail,
}: ResultsWorkspaceProps) {
  const [selectedEmailIdx, setSelectedEmailIdx] = useState(0);

  useEffect(() => {
    if (selectedEmailIdx >= emails.length && emails.length > 0) {
      setSelectedEmailIdx(0);
    }
  }, [emails.length, selectedEmailIdx]);

  const totalContacts = contacts.reduce((acc, item) => acc + item.contacts.length, 0);
  const totalInsights = research.reduce((acc, item) => acc + item.insights.length, 0);

  const tabs: TabItem<WorkspaceTab>[] = [
    {
      id: "companies",
      label: "Companies",
      count: companies.length,
      icon: <Building2 className="h-3.5 w-3.5" />,
    },
    {
      id: "contacts",
      label: "Contacts",
      count: totalContacts,
      icon: <Users className="h-3.5 w-3.5" />,
    },
    {
      id: "insights",
      label: "Web & Reddit",
      count: totalInsights,
      icon: <MessageSquareText className="h-3.5 w-3.5" />,
    },
    {
      id: "emails",
      label: "Email Studio",
      count: emails.length,
      icon: <Mail className="h-3.5 w-3.5" />,
    },
  ];

  const hasAnyData =
    companies.length > 0 || totalContacts > 0 || totalInsights > 0 || emails.length > 0;

  const activeDraft = emails[selectedEmailIdx] ?? emails[0];

  return (
    <div className="min-w-0 space-y-4">
      {/* Hero Banner with Architectural Silver Wave & Integrated Pill Tabs */}
      <div className="relative overflow-hidden rounded-2xl border border-[#e6e7ec] bg-gradient-to-br from-white via-[#f7f8fa] to-[#ebedf2] p-5 shadow-[0_1px_3px_rgba(17,19,24,0.04)] sm:p-6">
        <svg
          aria-hidden="true"
          viewBox="0 0 600 220"
          preserveAspectRatio="none"
          className="pointer-events-none absolute top-0 right-0 h-full w-2/3 opacity-85"
        >
          <defs>
            <linearGradient id="heroWaveA" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#d9dce3" stopOpacity="0.45" />
              <stop offset="100%" stopColor="#b8becb" stopOpacity="0.65" />
            </linearGradient>
            <linearGradient id="heroWaveB" x1="0" y1="1" x2="1" y2="0">
              <stop offset="0%" stopColor="#e6e8ee" stopOpacity="0.35" />
              <stop offset="100%" stopColor="#c7ccd6" stopOpacity="0.6" />
            </linearGradient>
          </defs>
          <path d="M220,0 C310,60 360,150 600,115 L600,0 Z" fill="url(#heroWaveA)" />
          <path d="M130,220 C270,130 390,95 600,40 L600,220 Z" fill="url(#heroWaveB)" />
        </svg>

        <div className="relative z-10 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-2xl font-bold tracking-tight text-[#111318] sm:text-3xl">
                Find. Engage. Grow.
              </h2>
              <p className="mt-1 text-xs text-zinc-600 sm:text-sm">
                AI-powered GTM research and outreach, in one place.
              </p>
            </div>

            {hasAnyData && (
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    downloadFile(
                      "outreach-results.json",
                      JSON.stringify({ companies, contacts, research, emails }, null, 2),
                      "application/json"
                    )
                  }
                >
                  <Download className="h-3.5 w-3.5" />
                  JSON
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    downloadFile(
                      "outreach-results.md",
                      formatMarkdownExport(companies, research, emails),
                      "text/markdown"
                    )
                  }
                >
                  <Download className="h-3.5 w-3.5" />
                  Markdown
                </Button>
              </div>
            )}
          </div>

          <AnimatedTabs items={tabs} activeId={activeTab} onChange={onChangeTab} />
        </div>
      </div>

      {/* Empty State or Populated Workspace */}
      {!hasAnyData ? (
        <SpotlightCard className="py-16 text-center sm:py-20">
          <div className="mx-auto max-w-md space-y-4">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-[#f1f2f5] text-[#111318]">
              <Crosshair className="h-6 w-6 stroke-[1.75]" />
            </div>
            <div className="space-y-1.5">
              <h3 className="text-base font-semibold text-[#111318]">No campaign results yet</h3>
              <p className="text-xs leading-relaxed text-zinc-500">
                Enter your target ICP and offering on the left, then launch the pipeline to find
                companies, decision makers, Reddit insights, and drafted emails.
              </p>
            </div>
            <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
              {canRunPipeline ? (
                <Button
                  type="button"
                  shimmer
                  size="lg"
                  disabled={busy}
                  onClick={onRunPipeline}
                  className="rounded-full px-6"
                >
                  <Play className="h-3.5 w-3.5 fill-current" />
                  Run Pipeline
                </Button>
              ) : (
                <Button
                  type="button"
                  shimmer
                  size="lg"
                  disabled={busy}
                  onClick={onLoadSampleAndRun}
                  className="rounded-full px-6"
                >
                  <Play className="h-3.5 w-3.5 fill-current" />
                  Load Sample &amp; Run
                </Button>
              )}
            </div>
          </div>
        </SpotlightCard>
      ) : (
        <>
          {activeTab === "companies" && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {companies.map((comp) => {
                const domain = getHostname(comp.website);
                return (
                  <SpotlightCard key={comp.website} className="flex flex-col justify-between gap-3">
                    <div className="space-y-2.5">
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex min-w-0 items-center gap-3">
                          <img
                            src={`https://www.google.com/s2/favicons?domain=${encodeURIComponent(domain)}&sz=64`}
                            alt=""
                            className="h-9 w-9 shrink-0 rounded-xl border border-[#e6e7ec] bg-[#fafbfc] object-contain p-1"
                            onError={(e) => {
                              e.currentTarget.style.display = "none";
                            }}
                          />
                          <div className="min-w-0">
                            <h3 className="truncate text-sm font-semibold text-[#111318]">
                              {comp.name}
                            </h3>
                            <a
                              href={comp.website}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex max-w-full items-center gap-1 truncate font-mono text-xs text-zinc-500 hover:text-[#111318]"
                            >
                              <span className="truncate">{domain}</span>
                              <ExternalLink className="h-3 w-3 shrink-0" />
                            </a>
                          </div>
                        </div>

                        <button
                          type="button"
                          onClick={() => onRemoveCompany(comp.website)}
                          title="Remove company"
                          className="shrink-0 cursor-pointer rounded-lg p-1.5 text-zinc-400 transition-colors hover:bg-rose-50 hover:text-rose-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>

                      <p className="text-xs leading-relaxed text-zinc-600">{comp.why_fit}</p>
                    </div>
                  </SpotlightCard>
                );
              })}
            </div>
          )}

          {activeTab === "contacts" && (
            <div className="space-y-4">
              {contacts.length === 0 ? (
                <EmptyTabState text="No contacts discovered yet. Run the full pipeline or click 'Contacts + Research'." />
              ) : (
                contacts.map((group) => (
                  <SpotlightCard key={group.name} className="space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="truncate text-sm font-semibold text-[#111318]">{group.name}</h3>
                      <Badge>{group.contacts.length} contacts</Badge>
                    </div>

                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      {group.contacts.map((person) => (
                        <div
                          key={`${group.name}-${person.email}`}
                          className="flex min-w-0 items-center justify-between gap-3 rounded-xl border border-[#eceef2] bg-[#fafbfc] p-3"
                        >
                          <div className="flex min-w-0 items-center gap-3">
                            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#111318] font-mono text-xs font-semibold text-white">
                              {getInitials(person.full_name)}
                            </div>
                            <div className="min-w-0 space-y-0.5">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span className="truncate text-sm font-medium text-[#111318]">
                                  {person.full_name}
                                </span>
                                <Badge variant={person.inferred ? "warning" : "success"}>
                                  {person.inferred ? "Inferred" : "Verified"}
                                </Badge>
                              </div>
                              <div className="truncate text-xs text-zinc-500">{person.title}</div>
                              <div className="truncate font-mono text-xs text-zinc-700">
                                {person.email}
                              </div>
                            </div>
                          </div>

                          <CopyButton text={person.email} label="Copy" />
                        </div>
                      ))}
                    </div>
                  </SpotlightCard>
                ))
              )}
            </div>
          )}

          {activeTab === "insights" && (
            <div className="space-y-4">
              {research.length === 0 ? (
                <EmptyTabState text="No website or Reddit insights gathered yet. Run the full pipeline or click 'Contacts + Research'." />
              ) : (
                research.map((item) => (
                  <SpotlightCard key={item.name} className="space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="truncate text-sm font-semibold text-[#111318]">{item.name}</h3>
                      <Badge>{item.insights.length} signals</Badge>
                    </div>
                    <ul className="space-y-2">
                      {item.insights.map((insight, idx) => {
                        const isReddit = /reddit|r\/\w+/i.test(insight);
                        return (
                          <li
                            key={`${item.name}-${idx}`}
                            className="flex items-start gap-2.5 rounded-xl border border-[#eceef2] bg-[#fafbfc] px-3.5 py-2.5 text-xs leading-relaxed text-zinc-700"
                          >
                            <Badge
                              variant={isReddit ? "warning" : "default"}
                              className="mt-0.5 text-[10px]"
                            >
                              {isReddit ? (
                                "Reddit"
                              ) : (
                                <span className="inline-flex items-center gap-1">
                                  <Globe className="h-2.5 w-2.5" />
                                  Web
                                </span>
                              )}
                            </Badge>
                            <span className="min-w-0 flex-1">{insight}</span>
                          </li>
                        );
                      })}
                    </ul>
                  </SpotlightCard>
                ))
              )}
            </div>
          )}

          {activeTab === "emails" && (
            <>
              {emails.length === 0 ? (
                <EmptyTabState text="No email drafts generated yet. Run the full pipeline or click 'Re-draft Emails'." />
              ) : (
                <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
                  {/* Recipient Draft List */}
                  <SpotlightCard className="p-3 xl:col-span-5">
                    <div className="mb-2 px-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                      Recipients ({emails.length})
                    </div>
                    <div className="max-h-[520px] space-y-1.5 overflow-y-auto pr-1">
                      {emails.map((draft, idx) => {
                        const selected = idx === selectedEmailIdx;
                        return (
                          <button
                            key={`${draft.company_name}-${draft.recipient_email}-${idx}`}
                            type="button"
                            onClick={() => setSelectedEmailIdx(idx)}
                            className={cn(
                              "w-full cursor-pointer rounded-xl border p-3 text-left transition-all",
                              selected
                                ? "border-[#111318] bg-[#111318] text-white"
                                : "border-[#eceef2] bg-[#fafbfc] text-[#111318] hover:border-[#cfd2da] hover:bg-white"
                            )}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate text-xs font-semibold">
                                {draft.recipient_name}
                              </span>
                              <Badge variant={draft.email_inferred ? "warning" : "success"}>
                                {draft.email_inferred ? "Inferred" : "Verified"}
                              </Badge>
                            </div>
                            <div
                              className={cn(
                                "mt-0.5 truncate text-[11px]",
                                selected ? "text-zinc-300" : "text-zinc-500"
                              )}
                            >
                              {draft.company_name} · {draft.recipient_title}
                            </div>
                            <div
                              className={cn(
                                "mt-1 truncate font-mono text-[11px]",
                                selected ? "text-zinc-200" : "text-zinc-600"
                              )}
                            >
                              {draft.subject}
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </SpotlightCard>

                  {/* Spacious Email Composer */}
                  {activeDraft && (
                    <SpotlightCard className="space-y-4 xl:col-span-7">
                      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#eceef2] pb-3">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <h3 className="text-sm font-semibold text-[#111318]">
                              {activeDraft.recipient_name}
                            </h3>
                            <Badge variant="accent">{activeDraft.company_name}</Badge>
                            <Badge variant="default" className="capitalize">
                              {activeDraft.style}
                            </Badge>
                          </div>
                          <div className="mt-1 truncate text-xs text-zinc-500">
                            {activeDraft.recipient_title} ·{" "}
                            <span className="font-mono text-[#111318]">
                              {activeDraft.recipient_email}
                            </span>
                          </div>
                        </div>

                        <div className="flex shrink-0 items-center gap-2">
                          <CopyButton
                            text={`To: ${activeDraft.recipient_email}\nSubject: ${activeDraft.subject}\n\n${activeDraft.body}`}
                            label="Copy"
                          />
                          <a
                            href={`mailto:${encodeURIComponent(
                              activeDraft.recipient_email
                            )}?subject=${encodeURIComponent(
                              activeDraft.subject
                            )}&body=${encodeURIComponent(activeDraft.body)}`}
                            className="inline-flex h-8 items-center gap-1.5 rounded-xl bg-[#111318] px-3 text-xs font-medium text-white transition-colors hover:bg-[#232732]"
                          >
                            <Send className="h-3.5 w-3.5" />
                            Send
                          </a>
                        </div>
                      </div>

                      <div className="space-y-3">
                        <div>
                          <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-zinc-500">
                            Subject
                          </label>
                          <input
                            type="text"
                            value={activeDraft.subject}
                            onChange={(e) =>
                              onUpdateEmail(selectedEmailIdx, { subject: e.target.value })
                            }
                            className="w-full rounded-xl border border-[#e2e4ea] bg-[#fafbfc] px-3 py-2 text-sm font-medium text-[#111318] focus:border-[#111318] focus:bg-white focus:outline-none"
                          />
                        </div>

                        <div>
                          <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-zinc-500">
                            Email Body (Editable)
                          </label>
                          <textarea
                            rows={11}
                            value={activeDraft.body}
                            onChange={(e) =>
                              onUpdateEmail(selectedEmailIdx, { body: e.target.value })
                            }
                            className="w-full rounded-xl border border-[#e2e4ea] bg-[#fafbfc] px-3.5 py-2.5 text-sm leading-relaxed text-[#111318] focus:border-[#111318] focus:bg-white focus:outline-none"
                          />
                        </div>
                      </div>
                    </SpotlightCard>
                  )}
                </div>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}

function EmptyTabState({ text }: { text: string }) {
  return (
    <SpotlightCard className="py-12 text-center">
      <p className="text-xs text-zinc-500">{text}</p>
    </SpotlightCard>
  );
}
