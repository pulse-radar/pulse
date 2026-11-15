import { AlertCircle, type LucideIcon } from "lucide-react";
import { AnimatePresence, motion, type Variants } from "motion/react";
import { forwardRef, useId, useState, type InputHTMLAttributes, type ReactNode } from "react";

import { cn } from "@/shared/lib/cn";

import { AuthBackdrop } from "./AuthBackdrop";
import { AuthShowcase } from "./AuthShowcase";
import { PulseWordmark } from "./PulseLogo";

const container: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.06, delayChildren: 0.1 } },
};
const item: Variants = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: { duration: 0.45, ease: [0.22, 1, 0.36, 1] } },
};

/** Staggered entrance wrapper for each block inside the auth card. */
export function AuthItem({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <motion.div variants={item} className={className}>
      {children}
    </motion.div>
  );
}

export interface AuthShellProps {
  eyebrow: string;
  title: string;
  subtitle: string;
  children: ReactNode;
}

/**
 * Brand layout for login/register. Always dark (data-theme scoped), with the animated
 * radar backdrop, a glass form card and — on large screens — the product showcase.
 */
export function AuthShell({ eyebrow, title, subtitle, children }: AuthShellProps) {
  return (
    <div data-theme="dark" className="dark relative min-h-dvh overflow-x-hidden bg-[#05070d] text-slate-100">
      <AuthBackdrop />

      <div className="relative z-10 mx-auto flex min-h-dvh w-full max-w-[1240px] flex-col px-4 py-6 sm:px-8 lg:py-10">
        <header className="flex items-center justify-between lg:hidden">
          <PulseWordmark />
        </header>

        <main className="grid flex-1 items-center gap-10 py-8 lg:grid-cols-[minmax(0,440px)_minmax(0,1fr)] lg:gap-14">
          <motion.section
            aria-labelledby="auth-title"
            initial={{ opacity: 0, y: 18, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
            className="relative mx-auto w-full max-w-[440px]"
          >
            {/* gradient hairline border */}
            <div aria-hidden="true" className="absolute -inset-px rounded-[26px] bg-[linear-gradient(140deg,rgba(129,140,248,0.55),rgba(255,255,255,0.06)_35%,rgba(255,255,255,0.04)_65%,rgba(34,211,238,0.45))]" />
            <div aria-hidden="true" className="absolute -inset-10 -z-10 rounded-[40px] bg-indigo-600/15 blur-3xl" />
            <motion.div
              variants={container}
              initial="hidden"
              animate="show"
              className="relative rounded-[25px] bg-[#0a0f1c]/85 p-6 shadow-[0_30px_80px_-24px_rgba(0,0,0,0.85)] backdrop-blur-md sm:p-9"
            >
              <AuthItem>
                <p className="text-[11px] font-semibold uppercase tracking-[0.3em] text-cyan-300/90">{eyebrow}</p>
                <h1 id="auth-title" className="mt-3 font-[var(--font-display)] text-[28px] font-bold leading-tight tracking-tight text-white sm:text-[32px]">
                  {title}
                </h1>
                <p className="mt-2 text-sm text-slate-400">{subtitle}</p>
              </AuthItem>
              {children}
            </motion.div>
          </motion.section>

          <AuthShowcase />
        </main>

        <footer className="flex flex-col items-center justify-between gap-2 text-[11px] text-slate-500 sm:flex-row">
          <span>PULSE © {new Date().getFullYear()} · Você coloca o trabalho. O PULSE garante que ele não passe batido.</span>
          <span className="flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" aria-hidden="true" />
            Conexão segura
          </span>
        </footer>
      </div>
    </div>
  );
}

export interface AuthFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  icon: LucideIcon;
  error?: string;
  trailing?: ReactNode;
}

/** Glass input with leading icon, focus glow and animated validation message. */
export const AuthField = forwardRef<HTMLInputElement, AuthFieldProps>(
  ({ label, icon: Icon, error, trailing, className, id, onFocus, onBlur, ...props }, ref) => {
    const generated = useId();
    const inputId = id ?? generated;
    const errorId = `${inputId}-error`;
    const [focused, setFocused] = useState(false);
    return (
      <div className="space-y-1.5">
        <label htmlFor={inputId} className="text-xs font-medium text-slate-300">
          {label}
        </label>
        <div
          className={cn(
            "group relative flex items-center rounded-2xl border bg-white/[0.04] transition-all duration-200",
            error
              ? "border-rose-400/60 shadow-[0_0_0_4px_rgba(244,63,94,0.12)]"
              : focused
                ? "border-indigo-400/70 bg-white/[0.06] shadow-[0_0_0_4px_rgba(99,102,241,0.18),0_0_30px_-6px_rgba(34,211,238,0.35)]"
                : "border-white/10 hover:border-white/20",
          )}
        >
          <Icon
            className={cn("ml-4 h-4 w-4 shrink-0 transition-colors", focused ? "text-cyan-300" : "text-slate-500")}
            aria-hidden="true"
          />
          <input
            ref={ref}
            id={inputId}
            aria-invalid={Boolean(error)}
            aria-describedby={error ? errorId : undefined}
            onFocus={(e) => {
              setFocused(true);
              onFocus?.(e);
            }}
            onBlur={(e) => {
              setFocused(false);
              onBlur?.(e);
            }}
            className={cn(
              "h-12 w-full min-w-0 bg-transparent px-3 text-[15px] text-white placeholder:text-slate-500 focus:outline-none",
              className,
            )}
            {...props}
          />
          {trailing}
        </div>
        <AnimatePresence initial={false}>
          {error && (
            <motion.p
              id={errorId}
              role="alert"
              initial={{ opacity: 0, height: 0, y: -4 }}
              animate={{ opacity: 1, height: "auto", y: 0 }}
              exit={{ opacity: 0, height: 0 }}
              className="flex items-center gap-1.5 text-xs text-rose-300"
            >
              <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {error}
            </motion.p>
          )}
        </AnimatePresence>
      </div>
    );
  },
);
AuthField.displayName = "AuthField";

/** Primary call-to-action with gradient, sheen sweep on hover and loading state. */
export function AuthSubmit({ loading, children }: { loading: boolean; children: ReactNode }) {
  return (
    <motion.button
      type="submit"
      disabled={loading}
      whileHover={loading ? undefined : { y: -1 }}
      whileTap={loading ? undefined : { scale: 0.985 }}
      className="group relative flex h-12 w-full items-center justify-center gap-2 overflow-hidden rounded-2xl bg-[linear-gradient(90deg,#6366f1_0%,#7c3aed_45%,#06b6d4_100%)] text-[15px] font-semibold text-white shadow-[0_12px_40px_-10px_rgba(99,102,241,0.9)] transition-shadow hover:shadow-[0_16px_50px_-10px_rgba(34,211,238,0.7)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:cursor-wait disabled:opacity-80 cursor-pointer"
    >
      <span
        aria-hidden="true"
        className="absolute inset-y-0 -left-1/3 w-1/3 -skew-x-12 bg-white/25 blur-md transition-transform duration-700 ease-out group-hover:translate-x-[400%] motion-reduce:hidden"
      />
      {loading && (
        <span aria-hidden="true" className="h-4 w-4 animate-spin rounded-full border-2 border-white/80 border-t-transparent" />
      )}
      <span className="relative">{children}</span>
    </motion.button>
  );
}

export function AuthError({ message }: { message: string | null }) {
  return (
    <AnimatePresence initial={false}>
      {message && (
        <motion.div
          role="alert"
          initial={{ opacity: 0, y: -6, height: 0 }}
          animate={{ opacity: 1, y: 0, height: "auto", x: [0, -6, 6, -4, 4, 0] }}
          exit={{ opacity: 0, height: 0 }}
          transition={{ duration: 0.4 }}
          className="overflow-hidden"
        >
          <div className="mt-5 flex items-start gap-2.5 rounded-2xl border border-rose-400/30 bg-rose-500/10 p-3 text-sm text-rose-200">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{message}</span>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
