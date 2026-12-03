import type { ButtonHTMLAttributes } from "react";
import { Loader2 } from "lucide-react";
import { cn } from "../../lib/utils";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
type ButtonSize = "sm" | "md" | "lg";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  shimmer?: boolean;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-[#111318] text-white hover:bg-[#1f232c] border border-[#111318] shadow-[0_2px_10px_rgba(17,19,24,0.16)]",
  secondary:
    "bg-white text-[#111318] hover:bg-[#f3f4f6] border border-[#e2e4ea]",
  ghost:
    "bg-transparent text-zinc-600 hover:bg-zinc-100 hover:text-[#111318] border border-transparent",
  danger:
    "bg-rose-50 text-rose-700 hover:bg-rose-100 border border-rose-200",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-xs gap-1.5",
  md: "h-9 px-3.5 text-xs sm:text-sm gap-2",
  lg: "h-10 px-5 text-sm gap-2",
};

export function Button({
  className,
  variant = "primary",
  size = "md",
  loading = false,
  shimmer = false,
  disabled,
  children,
  ...props
}: ButtonProps) {
  return (
    <button
      disabled={disabled || loading}
      className={cn(
        "relative inline-flex shrink-0 cursor-pointer items-center justify-center overflow-hidden rounded-xl font-medium transition-all duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#111318] disabled:cursor-not-allowed disabled:opacity-45",
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        className
      )}
      {...props}
    >
      {shimmer && !disabled && !loading && (
        <span
          aria-hidden="true"
          className="animate-shimmer pointer-events-none absolute inset-0 bg-gradient-to-r from-transparent via-white/15 to-transparent"
        />
      )}
      {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
      <span className="relative z-10 inline-flex items-center gap-2 whitespace-nowrap">{children}</span>
    </button>
  );
}
