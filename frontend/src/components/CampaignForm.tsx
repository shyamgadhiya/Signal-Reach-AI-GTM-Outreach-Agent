import { useState, type FormEvent } from "react";
import {
  BarChart3,
  Briefcase,
  Crosshair,
  Play,
  Search,
  Smile,
  Sparkles,
  Square,
  User,
  Users,
  Zap,
} from "lucide-react";
import { cn } from "../lib/utils";
import type { OptionsResponse } from "../types/outreach";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { SpotlightCard } from "./ui/spotlight-card";

interface CampaignFormProps {
  options: OptionsResponse | null;
  targetDesc: string;
  offeringDesc: string;
  maxCompanies: number;
  emailStyle: string;
  senderContext: string;
  busy: boolean;
  onChangeTarget: (val: string) => void;
  onChangeOffering: (val: string) => void;
  onChangeMaxCompanies: (val: number) => void;
  onChangeEmailStyle: (val: string) => void;
  onChangeSenderContext: (val: string) => void;
  onRunStreamPipeline: () => void;
  onRunCompanyStep: () => void;
  onCancelRun: () => void;
}

const DEFAULT_STYLES: Record<string, string> = {
  professional: "Crisp, executive tone",
  casual: "Warm, peer-to-peer tone",
  direct: "Ultra-concise BLUF",
  consultative: "Insight-led hook",
};

const STYLE_SHORT_SUBTITLES: Record<string, string> = {
  professional: "Crisp, executive tone",
  casual: "Warm, peer-to-peer tone",
  direct: "Ultra-concise",
  consultative: "Insight-led",
};

function StyleIcon({ styleKey, active }: { styleKey: string; active: boolean }) {
  const cls = cn("h-3.5 w-3.5 shrink-0", active ? "text-white" : "text-zinc-600");
  if (styleKey === "professional") return <Briefcase className={cls} />;
  if (styleKey === "casual") return <Smile className={cls} />;
  if (styleKey === "direct") return <Zap className={cls} />;
  return <BarChart3 className={cls} />;
}

export function CampaignForm({
  options,
  targetDesc,
  offeringDesc,
  maxCompanies,
  emailStyle,
  senderContext,
  busy,
  onChangeTarget,
  onChangeOffering,
  onChangeMaxCompanies,
  onChangeEmailStyle,
  onChangeSenderContext,
  onRunStreamPipeline,
  onRunCompanyStep,
  onCancelRun,
}: CampaignFormProps) {
  const stylesMap = options?.email_styles ?? DEFAULT_STYLES;
  const presetKeys = Object.keys(stylesMap);
  const isPreset = presetKeys.includes(emailStyle);
  const [customMode, setCustomMode] = useState(!isPreset && emailStyle.trim().length > 0);

  function loadSample() {
    onChangeTarget(
      "Series A-B B2B SaaS startups in marketing analytics or developer tools with active PLG motion"
    );
    onChangeOffering(
      "AI outbound engine that researches product signals + Reddit feedback to book qualified demos with GTM leaders"
    );
    onChangeMaxCompanies(3);
    onChangeSenderContext("Alex Rivera, Co-founder at SignalFlow (alex@signalflow.ai)");
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    onRunStreamPipeline();
  }

  const canSubmit = targetDesc.trim().length >= 3 && offeringDesc.trim().length >= 3 && !busy;

  return (
    <SpotlightCard className="p-4 sm:p-5">
      <form onSubmit={handleSubmit} className="space-y-4">
        {/* Target ICP */}
        <div className="space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <label
              htmlFor="target-desc"
              className="flex items-center gap-1.5 text-xs font-semibold text-[#111318]"
            >
              <Crosshair className="h-3.5 w-3.5 text-zinc-700" />
              Target ICP / Companies
            </label>
            <button
              type="button"
              onClick={loadSample}
              disabled={busy}
              className="inline-flex cursor-pointer items-center gap-1 text-[11px] font-medium text-zinc-500 transition-colors hover:text-[#111318] disabled:opacity-50"
            >
              <Sparkles className="h-3 w-3" />
              Sample
            </button>
          </div>
          <div className="relative">
            <textarea
              id="target-desc"
              rows={2}
              maxLength={2000}
              value={targetDesc}
              onChange={(e) => onChangeTarget(e.target.value)}
              placeholder="e.g. Series A B2B marketing or analytics startups..."
              className="w-full resize-y rounded-xl border border-[#e2e4ea] bg-[#fafbfc] px-3 py-2 text-xs leading-relaxed text-[#111318] placeholder:text-zinc-400 focus:border-[#111318] focus:bg-white focus:outline-none"
            />
            <span className="block text-right font-mono text-[10px] text-zinc-400">
              {targetDesc.length}/2000
            </span>
          </div>
        </div>

        {/* Offering */}
        <div className="space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <label
              htmlFor="offering-desc"
              className="flex items-center gap-1.5 text-xs font-semibold text-[#111318]"
            >
              <Briefcase className="h-3.5 w-3.5 text-zinc-700" />
              Your Offering / Value Prop
            </label>
            <span className="font-mono text-[10px] text-zinc-400">
              {offeringDesc.length}/2000
            </span>
          </div>
          <textarea
            id="offering-desc"
            rows={3}
            maxLength={2000}
            value={offeringDesc}
            onChange={(e) => onChangeOffering(e.target.value)}
            placeholder="e.g. AI GTM intelligence that turns website + Reddit signals into warm outreach..."
            className="w-full resize-y rounded-xl border border-[#e2e4ea] bg-[#fafbfc] px-3 py-2 text-xs leading-relaxed text-[#111318] placeholder:text-zinc-400 focus:border-[#111318] focus:bg-white focus:outline-none"
          />
        </div>

        {/* Account Volume Slider */}
        <div className="space-y-2 pt-0.5">
          <div className="flex items-center justify-between">
            <label htmlFor="max-companies" className="text-xs font-semibold text-[#111318]">
              Account Volume
            </label>
            <Badge variant="default" className="font-mono text-[11px]">
              {maxCompanies} {maxCompanies === 1 ? "company" : "companies"}
            </Badge>
          </div>
          <input
            id="max-companies"
            type="range"
            min={1}
            max={10}
            value={maxCompanies}
            onChange={(e) => onChangeMaxCompanies(Number(e.target.value))}
            className="studio-slider h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-[#e2e4ea]"
          />
          <div className="flex justify-between font-mono text-[10px] text-zinc-400">
            <span>1</span>
            <span>5</span>
            <span>10</span>
          </div>
        </div>

        {/* Outreach Style */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#111318]">Outreach Style</span>
            <button
              type="button"
              onClick={() => {
                const next = !customMode;
                setCustomMode(next);
                if (!next && !presetKeys.includes(emailStyle)) {
                  onChangeEmailStyle(presetKeys[0] ?? "professional");
                } else if (next && presetKeys.includes(emailStyle)) {
                  onChangeEmailStyle("");
                }
              }}
              className="cursor-pointer text-[11px] font-medium text-zinc-500 hover:text-[#111318]"
            >
              {customMode ? "Preset styles" : "Custom tone"}
            </button>
          </div>

          {!customMode ? (
            <div className="grid grid-cols-2 gap-2">
              {presetKeys.map((key) => {
                const active = emailStyle === key;
                return (
                  <button
                    key={key}
                    type="button"
                    title={stylesMap[key]}
                    onClick={() => onChangeEmailStyle(key)}
                    className={cn(
                      "cursor-pointer rounded-xl border p-2.5 text-left transition-all",
                      active
                        ? "border-[#111318] bg-[#111318] text-white shadow-xs"
                        : "border-[#e6e7ec] bg-[#fafbfc] text-[#111318] hover:border-[#cfd2da] hover:bg-white"
                    )}
                  >
                    <div className="flex items-center gap-1.5">
                      <StyleIcon styleKey={key} active={active} />
                      <span className="text-xs font-semibold capitalize">{key}</span>
                    </div>
                    <div
                      className={cn(
                        "mt-1 truncate text-[10px]",
                        active ? "text-zinc-300" : "text-zinc-500"
                      )}
                    >
                      {STYLE_SHORT_SUBTITLES[key] ?? stylesMap[key]}
                    </div>
                  </button>
                );
              })}
            </div>
          ) : (
            <input
              type="text"
              maxLength={300}
              value={emailStyle}
              onChange={(e) => onChangeEmailStyle(e.target.value)}
              placeholder="Describe tone, length, and CTA..."
              className="w-full rounded-xl border border-[#e2e4ea] bg-[#fafbfc] px-3 py-2 text-xs text-[#111318] placeholder:text-zinc-400 focus:border-[#111318] focus:bg-white focus:outline-none"
            />
          )}
        </div>

        {/* Sender Context */}
        <div className="space-y-1.5">
          <div className="flex items-center justify-between">
            <label htmlFor="sender-context" className="text-xs font-semibold text-[#111318]">
              Sender Context <span className="font-normal text-zinc-400">(optional)</span>
            </label>
            <span className="font-mono text-[10px] text-zinc-400">
              {senderContext.length}/500
            </span>
          </div>
          <div className="relative flex items-center">
            <User className="pointer-events-none absolute left-3 h-3.5 w-3.5 text-zinc-400" />
            <input
              id="sender-context"
              type="text"
              maxLength={500}
              value={senderContext}
              onChange={(e) => onChangeSenderContext(e.target.value)}
              placeholder="Name, Role, Company"
              className="w-full rounded-xl border border-[#e2e4ea] bg-[#fafbfc] py-2 pr-3 pl-8.5 text-xs text-[#111318] placeholder:text-zinc-400 focus:border-[#111318] focus:bg-white focus:outline-none"
            />
          </div>
        </div>

        {/* Persona Coverage */}
        {options?.target_personas && (
          <div className="space-y-2 pt-0.5">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[#111318]">
              <Users className="h-3.5 w-3.5 text-zinc-700" />
              Persona Coverage
            </div>
            <div className="flex flex-wrap gap-1.5">
              {options.target_personas.map((persona) => (
                <span
                  key={persona}
                  className="rounded-full border border-[#e6e7ec] bg-[#f8f9fb] px-2.5 py-1 text-[10px] font-medium text-zinc-600"
                >
                  {persona.split("(")[0].trim()}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* Primary & Secondary Actions */}
        <div className="space-y-2 pt-1">
          {!busy ? (
            <Button type="submit" shimmer size="lg" disabled={!canSubmit} className="w-full">
              <Play className="h-3.5 w-3.5 fill-current" />
              Run Live Multi-Agent Pipeline
            </Button>
          ) : (
            <Button type="button" variant="danger" size="lg" onClick={onCancelRun} className="w-full">
              <Square className="h-3.5 w-3.5 fill-current" />
              Stop Active Run
            </Button>
          )}
          <button
            type="button"
            disabled={!canSubmit}
            onClick={onRunCompanyStep}
            className="flex w-full cursor-pointer items-center justify-center gap-1.5 py-1.5 text-xs font-medium text-zinc-600 transition-colors hover:text-[#111318] disabled:cursor-not-allowed disabled:opacity-45"
          >
            <Search className="h-3.5 w-3.5" />
            Step 1 Only: Find Companies
          </button>
        </div>
      </form>
    </SpotlightCard>
  );
}
