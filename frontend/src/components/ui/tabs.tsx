import type { ReactNode } from "react";
import { cn } from "../../lib/utils";

export interface TabItem<T extends string> {
  id: T;
  label: string;
  count?: number;
  icon?: ReactNode;
}

interface AnimatedTabsProps<T extends string> {
  items: TabItem<T>[];
  activeId: T;
  onChange: (id: T) => void;
  className?: string;
}

/**
 * Monochrome pill tabs matching the hero navigation bar.
 */
export function AnimatedTabs<T extends string>({
  items,
  activeId,
  onChange,
  className,
}: AnimatedTabsProps<T>) {
  return (
    <div
      role="tablist"
      className={cn("inline-flex max-w-full flex-wrap items-center gap-2", className)}
    >
      {items.map((item) => {
        const active = item.id === activeId;
        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(item.id)}
            className={cn(
              "inline-flex cursor-pointer items-center gap-2 rounded-full px-3.5 py-2 text-xs font-medium transition-all duration-150",
              active
                ? "bg-[#111318] text-white shadow-[0_2px_10px_rgba(17,19,24,0.18)]"
                : "border border-[#e4e6eb] bg-white/95 text-zinc-700 hover:border-[#cfd2da] hover:bg-white"
            )}
          >
            {item.icon}
            <span className="whitespace-nowrap">{item.label}</span>
            {typeof item.count === "number" && (
              <span
                className={cn(
                  "inline-flex min-w-5 items-center justify-center rounded-full px-1.5 py-0.5 font-mono text-[10px] leading-none",
                  active
                    ? "bg-white/20 text-white"
                    : "bg-[#f1f2f5] text-zinc-600"
                )}
              >
                {item.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
