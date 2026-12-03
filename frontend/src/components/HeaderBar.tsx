import { useState } from "react";
import { ChevronDown, Cpu, RefreshCw, ShieldCheck, Sparkles, Users } from "lucide-react";
import type { AgentSummary, HealthResponse } from "../types/outreach";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";

interface HeaderBarProps {
  health: HealthResponse | null;
  healthError: string | null;
  checkingHealth: boolean;
  agents: AgentSummary[];
  onRefreshHealth: () => void;
}

export function HeaderBar({
  health,
  healthError,
  checkingHealth,
  agents,
  onRefreshHealth,
}: HeaderBarProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);

  const readyCount = health
    ? [
        health.google_configured,
        health.groq_configured,
        health.exa_configured,
        health.tavily_configured,
      ].filter(Boolean).length
    : 0;

  return (
    <header className="sticky top-0 z-30 border-b border-[#e6e7ec] bg-[#f6f7f9]/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-[#e2e4ea] bg-white text-[#111318] shadow-xs">
            <Sparkles className="h-4 w-4" />
          </div>
          <div className="flex items-baseline gap-1.5">
            <span className="text-sm font-bold tracking-tight text-[#111318] sm:text-base">
              SignalReach
            </span>
            <span className="text-sm font-medium text-zinc-500 sm:text-base">GTM</span>
          </div>
        </div>

        <div className="relative flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={() => setDrawerOpen((prev) => !prev)}
            className="inline-flex cursor-pointer items-center gap-2 rounded-full border border-[#e2e4ea] bg-white px-3.5 py-1.5 text-xs font-medium text-[#111318] shadow-2xs transition-colors hover:border-[#cfd2da] hover:bg-zinc-50"
          >
            <Users className="h-3.5 w-3.5 text-zinc-600" />
            <span
              className={`h-2 w-2 rounded-full ${
                health
                  ? readyCount >= 2
                    ? "bg-emerald-500"
                    : "bg-amber-500"
                  : "bg-rose-500"
              }`}
            />
            <span>
              {health ? `${readyCount}/4 Providers` : healthError ? "Offline" : "Syncing..."}
            </span>
            <ChevronDown className="h-3.5 w-3.5 text-zinc-500" />
          </button>

          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onRefreshHealth}
            loading={checkingHealth}
            title="Refresh backend status"
            className="h-8 w-8 rounded-full p-0"
          >
            {!checkingHealth && <RefreshCw className="h-3.5 w-3.5 text-zinc-600" />}
          </Button>

          {drawerOpen && (
            <div className="absolute top-11 right-0 z-50 w-80 rounded-2xl border border-[#e2e4ea] bg-white p-4 shadow-xl">
              <div className="mb-3 flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-xs font-semibold text-[#111318]">
                  <Cpu className="h-3.5 w-3.5 text-zinc-700" />
                  Backend Stack &amp; Guardrails
                </span>
                <button
                  type="button"
                  onClick={() => setDrawerOpen(false)}
                  className="cursor-pointer text-[11px] font-medium text-zinc-500 hover:text-[#111318]"
                >
                  Close
                </button>
              </div>

              {health ? (
                <div className="space-y-2 text-xs">
                  <div className="flex items-center justify-between rounded-xl border border-[#eceef2] bg-[#f8f9fb] px-3 py-2">
                    <span className="text-zinc-600">Primary LLM</span>
                    <Badge variant={health.google_configured ? "success" : "warning"}>
                      {health.gemini_model}
                    </Badge>
                  </div>
                  <div className="flex items-center justify-between rounded-xl border border-[#eceef2] bg-[#f8f9fb] px-3 py-2">
                    <span className="text-zinc-600">Fallback LLM</span>
                    <Badge variant={health.groq_configured ? "success" : "default"}>
                      {health.groq_model}
                    </Badge>
                  </div>
                  <div className="flex items-center justify-between rounded-xl border border-[#eceef2] bg-[#f8f9fb] px-3 py-2">
                    <span className="text-zinc-600">Search Failover</span>
                    <div className="flex items-center gap-1.5">
                      <Badge variant={health.exa_configured ? "success" : "warning"}>Exa</Badge>
                      <span className="text-zinc-400">→</span>
                      <Badge variant={health.tavily_configured ? "success" : "default"}>Tavily</Badge>
                    </div>
                  </div>
                  <div className="flex items-center justify-between rounded-xl border border-[#eceef2] bg-[#f8f9fb] px-3 py-2">
                    <span className="text-zinc-600">LangSmith Tracing</span>
                    <Badge variant={health.langsmith_enabled ? "success" : "default"}>
                      {health.langsmith_enabled ? "Active" : "Off"}
                    </Badge>
                  </div>
                </div>
              ) : (
                <p className="text-xs text-rose-600">
                  {healthError ?? "Could not connect to FastAPI backend."}
                </p>
              )}

              {agents.length > 0 && (
                <div className="mt-3 border-t border-[#eceef2] pt-3">
                  <div className="mb-2 flex items-center gap-1.5 text-[11px] font-medium text-zinc-500">
                    <ShieldCheck className="h-3.5 w-3.5 text-[#111318]" />
                    Configured Agents ({agents.length})
                  </div>
                  <div className="space-y-1.5">
                    {agents.map((a) => (
                      <div key={a.key} className="flex items-center justify-between text-[11px]">
                        <span className="font-mono text-[#111318]">{a.name}</span>
                        <span className="text-zinc-500">temp {a.temperature}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
