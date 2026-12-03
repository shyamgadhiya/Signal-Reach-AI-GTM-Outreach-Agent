import { useState } from "react";
import {
  Activity,
  Building2,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Circle,
  Loader2,
  Mail,
  MessageSquareText,
  Terminal,
  Users,
  XCircle,
} from "lucide-react";
import { cn } from "../lib/utils";
import type { AgentStepStatuses, StepStatus, TelemetryEntry } from "../types/outreach";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { SpotlightCard } from "./ui/spotlight-card";

interface PipelineStepperProps {
  statuses: AgentStepStatuses;
  progress: number;
  activeMessage: string;
  elapsedSeconds: number;
  logs: TelemetryEntry[];
  companyCount: number;
  contactCount: number;
  insightCount: number;
  emailCount: number;
  busy: boolean;
  onRunEnrichment: () => void;
  onRunEmailWriter: () => void;
}

function StatusIcon({ status }: { status: StepStatus }) {
  if (status === "running") return <Loader2 className="h-4 w-4 animate-spin text-[#111318]" />;
  if (status === "done") return <CheckCircle2 className="h-4 w-4 text-emerald-600" />;
  if (status === "error") return <XCircle className="h-4 w-4 text-rose-600" />;
  return <Circle className="h-4 w-4 text-zinc-300" />;
}

export function PipelineStepper({
  statuses,
  progress,
  activeMessage,
  elapsedSeconds,
  logs,
  companyCount,
  contactCount,
  insightCount,
  emailCount,
  busy,
  onRunEnrichment,
  onRunEmailWriter,
}: PipelineStepperProps) {
  const [showLogs, setShowLogs] = useState(true);

  const steps = [
    {
      key: "company_finder" as const,
      label: "1. Company Finder",
      agentId: "company_finder",
      metric: `${companyCount} accounts`,
      icon: Building2,
    },
    {
      key: "contact_finder" as const,
      label: "2a. Contacts",
      agentId: "contact_finder",
      metric: `${contactCount} contacts`,
      icon: Users,
    },
    {
      key: "research" as const,
      label: "2b. Web + Reddit",
      agentId: "research_agent",
      metric: `${insightCount} signals`,
      icon: MessageSquareText,
    },
    {
      key: "email_writer" as const,
      label: "3. Email Writer",
      agentId: "email_writer",
      metric: `${emailCount} drafts`,
      icon: Mail,
    },
  ];

  const runningNames = steps
    .filter((s) => statuses[s.key] === "running")
    .map((s) => s.agentId);

  return (
    <SpotlightCard className="space-y-4 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[#111318]">
              <Activity className="h-4 w-4 text-[#111318]" />
              Live Agent Progress
            </h2>
            {runningNames.length > 0 ? (
              <Badge variant="accent">Running: {runningNames.join(" + ")}</Badge>
            ) : progress === 100 ? (
              <Badge variant="success">Completed</Badge>
            ) : (
              <Badge variant="default">Standby</Badge>
            )}
            {(busy || elapsedSeconds > 0) && (
              <span className="font-mono text-[11px] text-zinc-500">
                {elapsedSeconds.toFixed(1)}s
              </span>
            )}
          </div>
          <p className="mt-1 truncate text-xs text-zinc-500">{activeMessage}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={busy || companyCount === 0}
            onClick={onRunEnrichment}
          >
            Contacts + Research
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={busy || companyCount === 0 || contactCount === 0}
            onClick={onRunEmailWriter}
          >
            Re-draft Emails
          </Button>
        </div>
      </div>

      {/* Monochrome Progress Track */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between font-mono text-[11px] text-zinc-500">
          <span>LangGraph Workflow</span>
          <span className="font-semibold text-[#111318]">{Math.round(progress)}%</span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full bg-[#eceef2]">
          <div
            className="h-full rounded-full bg-[#111318] transition-all duration-300 ease-out"
            style={{ width: `${Math.max(0, Math.min(100, progress))}%` }}
          />
        </div>
      </div>

      {/* 4 Agent Nodes */}
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 xl:grid-cols-4">
        {steps.map((step) => {
          const status = statuses[step.key];
          const Icon = step.icon;
          return (
            <div
              key={step.key}
              className={cn(
                "flex min-w-0 items-center justify-between gap-2 rounded-xl border px-3 py-2.5 transition-all",
                status === "running" && "border-[#111318] bg-[#f4f5f8] shadow-2xs",
                status === "done" && "border-emerald-200 bg-emerald-50/50",
                status === "error" && "border-rose-200 bg-rose-50/60",
                status === "idle" && "border-[#eceef2] bg-[#fafbfc]"
              )}
            >
              <div className="flex min-w-0 items-center gap-2.5">
                <div
                  className={cn(
                    "flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border",
                    status === "running"
                      ? "border-[#111318] bg-[#111318] text-white"
                      : status === "done"
                        ? "border-emerald-200 bg-white text-emerald-700"
                        : "border-[#e6e7ec] bg-white text-zinc-600"
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                </div>
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold text-[#111318]">{step.label}</div>
                  <div className="truncate font-mono text-[10px] text-zinc-500">{step.metric}</div>
                </div>
              </div>
              <div className="shrink-0">
                <StatusIcon status={status} />
              </div>
            </div>
          );
        })}
      </div>

      {/* Live Telemetry Feed */}
      <div className="rounded-xl border border-[#e6e7ec] bg-[#f8f9fb]">
        <button
          type="button"
          onClick={() => setShowLogs((prev) => !prev)}
          className="flex w-full cursor-pointer items-center justify-between px-3 py-2 text-left text-xs text-zinc-700 hover:text-[#111318]"
        >
          <span className="flex items-center gap-2 font-mono text-[11px] font-medium">
            <Terminal className="h-3.5 w-3.5 text-[#111318]" />
            Live Agent Telemetry
            <span className="rounded-full bg-[#e6e7ec] px-1.5 py-0.5 text-[10px] text-zinc-700">
              {logs.length}
            </span>
          </span>
          {showLogs ? (
            <ChevronUp className="h-3.5 w-3.5 text-zinc-500" />
          ) : (
            <ChevronDown className="h-3.5 w-3.5 text-zinc-500" />
          )}
        </button>

        {showLogs && (
          <div className="max-h-36 overflow-y-auto border-t border-[#e6e7ec] px-3 py-2 font-mono text-[11px]">
            {logs.length === 0 ? (
              <div className="py-1.5 text-zinc-400">
                Waiting for pipeline launch — Exa/Tavily search hits and Gemini/Groq synthesis stream here live.
              </div>
            ) : (
              <div className="space-y-1">
                {logs.map((entry) => (
                  <div key={entry.id} className="flex items-start gap-2 leading-relaxed">
                    <span className="shrink-0 text-zinc-400">{entry.timestamp}</span>
                    <span
                      className={cn(
                        "shrink-0 rounded border px-1.5 py-0.2 text-[10px]",
                        entry.level === "error"
                          ? "border-rose-200 bg-rose-50 text-rose-700"
                          : entry.level === "warn"
                            ? "border-amber-200 bg-amber-50 text-amber-700"
                            : "border-[#e2e4ea] bg-white text-[#111318]"
                      )}
                    >
                      {entry.provider ?? entry.source}
                    </span>
                    <span className="min-w-0 break-words text-zinc-700">{entry.message}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </SpotlightCard>
  );
}
