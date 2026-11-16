import { cn } from "@/shared/lib/cn";

/** Accessible progress bar; animates width smoothly (disabled for reduced motion). */
export function ProgressBar({
  value,
  label,
  size = "md",
  showValue = false,
  className,
}: {
  value: number;
  label: string;
  size?: "sm" | "md";
  showValue?: boolean;
  className?: string;
}) {
  const pct = Math.max(0, Math.min(100, Math.round(value)));
  const done = pct === 100;
  return (
    <div className={cn("flex items-center gap-2", className)}>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
        className={cn("w-full overflow-hidden rounded-full bg-[var(--bg-surface-muted)]", size === "sm" ? "h-1.5" : "h-2")}
      >
        <div
          className={cn(
            "h-full rounded-full transition-[width,background-color] duration-500 ease-out motion-reduce:transition-none",
            done ? "bg-[var(--state-completed-fg)]" : "bg-[var(--accent-primary)]",
          )}
          style={{ width: `${pct}%` }}
        />
      </div>
      {showValue && (
        <span className={cn("shrink-0 font-mono text-xs tabular-nums", done ? "text-[var(--state-completed-fg)]" : "text-[var(--text-secondary)]")}>
          {pct}%
        </span>
      )}
    </div>
  );
}
