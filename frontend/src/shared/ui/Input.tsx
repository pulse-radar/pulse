import { forwardRef, useId, type InputHTMLAttributes } from "react";

import { cn } from "@/shared/lib/cn";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  helperText?: string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ className, label, error, helperText, id, ...props }, ref) => {
    const generatedId = useId();
    const inputId = id ?? generatedId;

    return (
      <div className="flex flex-col gap-1.5">
        {label && (
          <label
            htmlFor={inputId}
            className="text-xs font-medium text-[var(--text-secondary)]"
          >
            {label}
          </label>
        )}
        <input
          ref={ref}
          id={inputId}
          aria-invalid={Boolean(error)}
          className={cn(
            "min-h-11 w-full rounded-[var(--radius-sm)] border bg-[var(--bg-surface)] px-3.5 text-sm text-[var(--text-primary)]",
            "placeholder:text-[var(--text-muted)] transition-colors duration-150",
            "focus:outline-none focus:ring-2 focus:ring-[var(--accent-ring)]",
            error
              ? "border-[var(--state-today-fg)] focus:ring-[var(--state-today-glow)]"
              : "border-[var(--border-default)] focus:border-[var(--accent-primary)]",
            className,
          )}
          {...props}
        />
        {error ? (
          <p className="text-xs text-[var(--state-today-fg)]" role="alert">
            {error}
          </p>
        ) : helperText ? (
          <p className="text-xs text-[var(--text-muted)]">{helperText}</p>
        ) : null}
      </div>
    );
  },
);

Input.displayName = "Input";

