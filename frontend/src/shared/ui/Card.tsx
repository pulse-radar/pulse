import type { HTMLAttributes } from "react";

import { cn } from "@/shared/lib/cn";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  elevated?: boolean;
  /** Lifts slightly with an accent glow on hover (for clickable cards). */
  interactive?: boolean;
}

export function Card({ className, elevated = false, interactive = false, children, ...props }: CardProps) {
  return (
    <div
      className={cn(
        "relative rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-5 pulse-glass",
        elevated ? "shadow-[var(--shadow-sm)]" : "shadow-[var(--shadow-xs)]",
        interactive && "pulse-hover-lift",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}
