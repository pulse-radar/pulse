import { Repeat } from "lucide-react";

import { cn } from "@/shared/lib/cn";

/** Rules understood by the API: DAILY | WEEKDAYS | WEEKLY:0,2 | MONTHLY:5 (0 = Monday). */
export type RecurrenceRule = string | null;

const WEEKDAYS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
const WEEKDAY_NAMES = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"];

type Kind = "NONE" | "DAILY" | "WEEKDAYS" | "WEEKLY" | "MONTHLY";

function parse(rule: RecurrenceRule): { kind: Kind; days: number[]; day: number } {
  if (!rule) return { kind: "NONE", days: [], day: 1 };
  if (rule === "DAILY" || rule === "WEEKDAYS") return { kind: rule, days: [], day: 1 };
  const [k, arg] = rule.split(":");
  if (k === "WEEKLY") return { kind: "WEEKLY", days: arg.split(",").map(Number), day: 1 };
  if (k === "MONTHLY") return { kind: "MONTHLY", days: [], day: Number(arg) };
  return { kind: "NONE", days: [], day: 1 };
}

export function describeRecurrence(rule: RecurrenceRule): string | null {
  if (!rule) return null;
  const r = parse(rule);
  if (r.kind === "DAILY") return "Todo dia";
  if (r.kind === "WEEKDAYS") return "Dias úteis (seg a sex)";
  if (r.kind === "MONTHLY") return `Todo mês no dia ${r.day}`;
  if (r.kind === "WEEKLY") {
    const names = [...r.days].sort().map((d) => WEEKDAY_NAMES[d]);
    if (names.length === 1) return `${names[0] === "sábado" || names[0] === "domingo" ? "Todo" : "Toda"} ${names[0]}`;
    return `Toda ${names.slice(0, -1).join(", ")} e ${names[names.length - 1]}`;
  }
  return null;
}

/** "Repetir" control. `anchor` (the due date) suggests the weekday/day of month. */
export function RecurrencePicker({
  value,
  onChange,
  anchor,
  id = "recurrence",
}: {
  value: RecurrenceRule;
  onChange: (rule: RecurrenceRule) => void;
  anchor?: Date | null;
  id?: string;
}) {
  const current = parse(value);
  const anchorWeekday = anchor ? (anchor.getDay() + 6) % 7 : 0;
  const anchorDay = anchor ? anchor.getDate() : 1;

  const setKind = (kind: Kind) => {
    if (kind === "NONE") onChange(null);
    else if (kind === "DAILY" || kind === "WEEKDAYS") onChange(kind);
    else if (kind === "WEEKLY") onChange(`WEEKLY:${current.kind === "WEEKLY" ? current.days.join(",") : anchorWeekday}`);
    else onChange(`MONTHLY:${current.kind === "MONTHLY" ? current.day : anchorDay}`);
  };

  const toggleDay = (d: number) => {
    const days = current.days.includes(d) ? current.days.filter((x) => x !== d) : [...current.days, d];
    if (days.length === 0) return; // at least one day
    onChange(`WEEKLY:${[...days].sort().join(",")}`);
  };

  return (
    <div className="space-y-2">
      <label htmlFor={id} className="flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)]">
        <Repeat className="h-3.5 w-3.5" aria-hidden="true" />
        Repetir
      </label>
      <select
        id={id}
        value={current.kind}
        onChange={(e) => setKind(e.target.value as Kind)}
        className="min-h-11 w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
      >
        <option value="NONE">Não repete</option>
        <option value="DAILY">Todo dia</option>
        <option value="WEEKDAYS">Dias úteis (seg a sex)</option>
        <option value="WEEKLY">Toda semana…</option>
        <option value="MONTHLY">Todo mês…</option>
      </select>

      {current.kind === "WEEKLY" && (
        <div role="group" aria-label="Dias da semana" className="flex flex-wrap gap-1.5">
          {WEEKDAYS.map((label, d) => {
            const on = current.days.includes(d);
            return (
              <button
                key={label}
                type="button"
                aria-pressed={on}
                onClick={() => toggleDay(d)}
                className={cn(
                  "h-9 min-w-11 rounded-full border px-2 text-xs font-semibold transition-colors cursor-pointer",
                  on
                    ? "border-[var(--accent-primary)] bg-[var(--accent-primary)] text-white"
                    : "border-[var(--border-default)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--accent-primary)]",
                )}
              >
                {label}
              </button>
            );
          })}
        </div>
      )}

      {current.kind === "MONTHLY" && (
        <label className="flex items-center gap-2 text-sm text-[var(--text-secondary)]">
          No dia
          <input
            type="number"
            min={1}
            max={31}
            aria-label="Dia do mês"
            value={current.day}
            onChange={(e) => {
              const n = Math.min(31, Math.max(1, Number(e.target.value) || 1));
              onChange(`MONTHLY:${n}`);
            }}
            className="h-9 w-20 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2 text-sm text-[var(--text-primary)]"
          />
          de cada mês
        </label>
      )}

      {value && (
        <p className="text-xs text-[var(--text-muted)]">
          {describeRecurrence(value)}. Ao concluir, o PULSE cria a próxima automaticamente.
        </p>
      )}
    </div>
  );
}
