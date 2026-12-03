import { Building2, Globe, Home, Mail, Users, Zap } from "lucide-react";
import { cn } from "../lib/utils";

export type NavSection = "home" | "companies" | "contacts" | "insights" | "emails";

interface SidebarNavProps {
  activeSection: NavSection;
  counts: {
    companies: number;
    contacts: number;
    insights: number;
    emails: number;
  };
  onSelect: (section: NavSection) => void;
}

export function SidebarNav({ activeSection, counts, onSelect }: SidebarNavProps) {
  const items: {
    id: NavSection;
    label: string;
    count?: number;
    icon: typeof Home;
  }[] = [
    { id: "home", label: "Home", icon: Home },
    { id: "companies", label: "Companies", count: counts.companies, icon: Building2 },
    { id: "contacts", label: "Contacts", count: counts.contacts, icon: Users },
    { id: "insights", label: "Web & Reddit", count: counts.insights, icon: Globe },
    { id: "emails", label: "Email Studio", count: counts.emails, icon: Mail },
  ];

  return (
    <aside className="flex flex-col justify-between lg:min-h-[calc(100vh-7rem)]">
      <nav aria-label="Workspace sections" className="flex flex-row gap-1 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible lg:pb-0">
        {items.map((item) => {
          const active = activeSection === item.id;
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelect(item.id)}
              className={cn(
                "flex shrink-0 cursor-pointer items-center justify-between gap-3 rounded-xl px-3 py-2.5 text-left text-[13px] transition-all",
                active
                  ? "bg-[#eaecf0] font-semibold text-[#111318]"
                  : "font-medium text-zinc-500 hover:bg-white/80 hover:text-[#111318]"
              )}
            >
              <span className="flex items-center gap-2.5">
                <Icon className={cn("h-4 w-4", active ? "text-[#111318]" : "text-zinc-500")} />
                <span className="whitespace-nowrap">{item.label}</span>
              </span>
              {typeof item.count === "number" && item.count > 0 && (
                <span
                  className={cn(
                    "rounded-full px-1.5 py-0.5 font-mono text-[10px] leading-none",
                    active
                      ? "bg-[#111318] text-white"
                      : "bg-[#eaecf0] text-zinc-600"
                  )}
                >
                  {item.count}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="hidden border-t border-[#e6e7ec] pt-4 lg:block">
        <div className="flex items-start gap-2 px-2">
          <Zap className="mt-0.5 h-3.5 w-3.5 shrink-0 text-zinc-700" />
          <p className="text-[11px] leading-snug text-zinc-500">
            Smart Outreach.
            <br />
            Greater Reach.
          </p>
        </div>
      </div>
    </aside>
  );
}
