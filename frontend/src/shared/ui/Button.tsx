import { forwardRef, type ButtonHTMLAttributes } from "react";
import { motion } from "motion/react";

import { cn } from "@/shared/lib/cn";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
}

const variantStyles: Record<ButtonVariant, string> = {
  primary:
    "bg-[image:var(--accent-gradient)] text-white shadow-[var(--accent-glow)] hover:brightness-110 hover:shadow-[0_14px_40px_-10px_rgba(99,102,241,0.8)]",
  secondary:
    "bg-[var(--bg-surface-elevated)] text-[var(--text-primary)] border border-[var(--border-default)] hover:bg-[var(--bg-surface-hover)] shadow-[var(--shadow-xs)]",
  ghost:
    "bg-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-surface-hover)]",
  danger:
    "bg-[var(--state-today-fg)] text-white hover:opacity-90 shadow-[var(--shadow-xs)]",
};

const sizeStyles: Record<ButtonSize, string> = {
  sm: "min-h-9 px-3 text-xs gap-1.5 rounded-[var(--radius-sm)]",
  md: "min-h-11 px-4 text-sm gap-2 rounded-[var(--radius-sm)]",
  lg: "min-h-12 px-5 text-base gap-2.5 rounded-[var(--radius-md)]",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "primary", size = "md", loading = false, disabled, children, ...props }, ref) => {
    const isDisabled = disabled || loading;

    return (
      <motion.button
        ref={ref}
        whileTap={isDisabled ? undefined : { scale: 0.98 }}
        transition={{ duration: 0.12 }}
        disabled={isDisabled}
        className={cn(
          "inline-flex items-center justify-center font-medium select-none cursor-pointer",
          "transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-[var(--accent-primary)]",
          "disabled:opacity-50 disabled:cursor-not-allowed",
          variantStyles[variant],
          sizeStyles[size],
          className,
        )}
        {...(props as Record<string, unknown>)}
      >
        {loading && (
          <span
            aria-hidden="true"
            className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"
          />
        )}
        {children}
      </motion.button>
    );
  },
);

Button.displayName = "Button";

