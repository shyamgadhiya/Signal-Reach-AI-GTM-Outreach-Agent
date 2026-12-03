import { useRef, useState, type HTMLAttributes, type MouseEvent } from "react";
import { cn } from "../../lib/utils";

interface SpotlightCardProps extends HTMLAttributes<HTMLDivElement> {
  spotlightColor?: string;
}

/**
 * Crisp white editorial surface card with subtle monochrome hover sheen.
 */
export function SpotlightCard({
  className,
  children,
  spotlightColor = "rgba(17, 19, 24, 0.035)",
  ...props
}: SpotlightCardProps) {
  const cardRef = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState({ x: 0, y: 0, opacity: 0 });

  function handleMouseMove(event: MouseEvent<HTMLDivElement>) {
    const rect = cardRef.current?.getBoundingClientRect();
    if (!rect) return;
    setPos({
      x: event.clientX - rect.left,
      y: event.clientY - rect.top,
      opacity: 1,
    });
  }

  return (
    <div
      ref={cardRef}
      onMouseMove={handleMouseMove}
      onMouseLeave={() => setPos((prev) => ({ ...prev, opacity: 0 }))}
      className={cn(
        "relative min-w-0 overflow-hidden rounded-2xl border border-[#e6e7ec] bg-white p-5 shadow-[0_1px_3px_rgba(17,19,24,0.04)] transition-colors duration-200 hover:border-[#d4d6de]",
        className
      )}
      {...props}
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -inset-px transition-opacity duration-300"
        style={{
          opacity: pos.opacity,
          background: `radial-gradient(380px circle at ${pos.x}px ${pos.y}px, ${spotlightColor}, transparent 48%)`,
        }}
      />
      <div className="relative z-10 min-w-0">{children}</div>
    </div>
  );
}
