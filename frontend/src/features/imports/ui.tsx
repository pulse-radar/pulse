import { AlertCircle, AlertTriangle, Check, Info } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/shared/lib/cn";

import { SOURCE_META, STEPS, type ImportStep } from "./logic";
import type { FieldProvenance, ImportWarning } from "./types";

export const fieldClass =
  "min-h-11 w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-ring)] disabled:opacity-60";

export const labelClass = "text-xs font-medium text-[var(--text-secondary)]";

export function Field({ label, htmlFor, children, hint }: { label: string; htmlFor?: string; children: ReactNode; hint?: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <label htmlFor={htmlFor} className={labelClass}>
        {label}
      </label>
      {children}
      {hint && <div className="text-[11px] text-[var(--text-muted)]">{hint}</div>}
    </div>
  );
}

export function ImportStepper({ current, steps }: { current: ImportStep; steps: ImportStep[] }) {
  const visible = STEPS.filter((s) => steps.includes(s.key));
  const idx = Math.max(0, visible.findIndex((s) => s.key === current));
  const pct = visible.length > 1 ? (idx / (visible.length - 1)) * 100 : 0;
  return (
    <nav aria-label="Etapas da importação">
      {/* Compact mobile variant */}
      <div className="lg:hidden">
        <div className="flex items-center justify-between text-xs">
          <span className="font-semibold text-[var(--text-primary)]">{visible[idx]?.label}</span>
          <span className="text-[var(--text-muted)]">
            Etapa {idx + 1} de {visible.length}
          </span>
        </div>
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[var(--bg-surface-muted)]">
          <div
            className="h-full rounded-full bg-[var(--accent-primary)] transition-all duration-300"
            style={{ width: `${Math.max(8, pct)}%` }}
          />
        </div>
      </div>
      <ol className="hidden items-center gap-2 lg:flex">
        {visible.map((s, i) => {
          const done = i < idx;
          const active = i === idx;
          return (
            <li key={s.key} className="flex min-w-0 flex-1 items-center gap-2" aria-current={active ? "step" : undefined}>
              <span
                className={cn(
                  "flex h-7 w-7 shrink-0 items-center justify-center rounded-full border text-xs font-semibold transition-colors",
                  done && "border-[var(--accent-primary)] bg-[var(--accent-primary)] text-white",
                  active && "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]",
                  !done && !active && "border-[var(--border-default)] text-[var(--text-muted)]",
                )}
              >
                {done ? <Check className="h-3.5 w-3.5" aria-hidden="true" /> : i + 1}
              </span>
              <span
                className={cn(
                  "truncate text-xs font-medium",
                  active ? "text-[var(--text-primary)]" : "text-[var(--text-muted)]",
                )}
              >
                {s.label}
              </span>
              {i < visible.length - 1 && (
                <span
                  aria-hidden="true"
                  className={cn("h-px min-w-4 flex-1", done ? "bg-[var(--accent-primary)]" : "bg-[var(--border-subtle)]")}
                />
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

const toneClass = {
  ok: "text-[var(--state-normal-fg)] bg-[var(--state-normal-bg)] border-[var(--state-normal-border)]",
  info: "text-[var(--accent-primary)] bg-[var(--accent-primary-subtle)] border-transparent",
  warn: "text-[var(--state-upcoming-fg)] bg-[var(--state-upcoming-bg)] border-[var(--state-upcoming-border)]",
  danger: "text-[var(--state-today-fg)] bg-[var(--state-today-bg)] border-[var(--state-today-border)]",
  muted: "text-[var(--text-muted)] bg-[var(--bg-surface-muted)] border-transparent",
  user: "text-[var(--state-completed-fg)] bg-[var(--state-completed-bg)] border-[var(--state-completed-border)]",
} as const;

export function SourceBadge({ provenance }: { provenance?: FieldProvenance }) {
  if (!provenance || provenance.source === "MISSING") return null;
  const meta = SOURCE_META[provenance.source];
  const title = [meta.hint, provenance.evidence ? `Trecho: "${provenance.evidence}"` : null, provenance.note]
    .filter(Boolean)
    .join("\n");
  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center rounded-[var(--radius-full)] border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide",
        toneClass[meta.tone],
      )}
    >
      {meta.label}
    </span>
  );
}

export function WarningList({ warnings, compact = false }: { warnings: ImportWarning[]; compact?: boolean }) {
  if (!warnings.length) return null;
  return (
    <ul className={cn("space-y-1.5", compact && "space-y-1")}>
      {warnings.map((w, i) => {
        const Icon = w.severity === "error" ? AlertCircle : w.severity === "warning" ? AlertTriangle : Info;
        return (
          <li
            key={`${w.code}-${i}`}
            className={cn(
              "flex items-start gap-2 rounded-[var(--radius-sm)] px-2.5 py-1.5 text-xs leading-snug",
              w.severity === "error" && "bg-[var(--state-today-bg)] text-[var(--state-today-fg)]",
              w.severity === "warning" && "bg-[var(--state-upcoming-bg)] text-[var(--state-upcoming-fg)]",
              w.severity === "info" && "bg-[var(--bg-surface-muted)] text-[var(--text-secondary)]",
            )}
          >
            <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>
              <span className="sr-only">
                {w.severity === "error" ? "Erro: " : w.severity === "warning" ? "Aviso: " : "Informação: "}
              </span>
              {w.message}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

export function StatTile({ label, value, tone = "default" }: { label: string; value: number; tone?: "default" | "ok" | "warn" | "danger" | "accent" }) {
  return (
    <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2.5">
      <p className="text-[11px] font-medium text-[var(--text-muted)]">{label}</p>
      <p
        className={cn(
          "mt-0.5 font-[var(--font-display)] text-xl font-bold tabular-nums",
          tone === "ok" && "text-[var(--state-normal-fg)]",
          tone === "warn" && "text-[var(--state-upcoming-fg)]",
          tone === "danger" && "text-[var(--state-today-fg)]",
          tone === "accent" && "text-[var(--accent-primary)]",
          tone === "default" && "text-[var(--text-primary)]",
        )}
      >
        {value}
      </p>
    </div>
  );
}
