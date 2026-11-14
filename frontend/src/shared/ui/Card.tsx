import type { HTMLAttributes } from "react";

import { cn } from "@/shared/lib/cn";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  elevated?: boolean;
}

export function Card({ className, elevated = false, children, ...props }: CardProps) {
  return (
    <div
      className={cn(
        "rounded-[var(--radius-lg)] border border-[var(--border-subtle)] p-5",
        elevated
          ? "bg-[var(--bg-surface-elevated)] shadow-[var(--shadow-sm)]"
          : "bg-[var(--bg-surface)] shadow-[var(--shadow-xs)]",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}

