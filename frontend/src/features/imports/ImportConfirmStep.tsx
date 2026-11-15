import { ArrowLeft, BellRing, CalendarClock, CheckCircle2, FolderKanban, ListChecks, User } from "lucide-react";

import { Button, Card } from "@/shared/ui";

import { formatShortDate, formatTime } from "./logic";
import type { ImportItemsResponse } from "./types";

export interface ImportConfirmStepProps {
  data: ImportItemsResponse;
  confirming: boolean;
  error: string | null;
  onBack: () => void;
  onConfirm: () => void;
}

export function ImportConfirmStep({ data, confirming, error, onBack, onConfirm }: ImportConfirmStepProps) {
  const selected = data.items.filter((i) => i.selected);
  const withDue = selected.filter((i) => i.data.due_date).length;
  const withAssignee = selected.filter((i) => i.data.assignee_id).length;
  const withProject = selected.filter((i) => i.data.project_id).length;
  const checklist = selected.reduce((n, i) => n + i.data.checklist.length, 0);
  const deps = selected.reduce((n, i) => n + i.data.depends_on.length, 0);
  const ignored = data.summary.total - selected.length;

  const facts = [
    { icon: CalendarClock, label: "Com prazo", value: `${withDue} de ${selected.length}` },
    { icon: User, label: "Com responsável", value: `${withAssignee} de ${selected.length}` },
    { icon: FolderKanban, label: "Em projeto", value: `${withProject} de ${selected.length}` },
    { icon: ListChecks, label: "Itens de checklist", value: String(checklist) },
  ];

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Card className="p-4 sm:p-6">
        <h2 className="font-[var(--font-display)] text-lg font-bold text-[var(--text-primary)]">
          Confirmar importação
        </h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Serão criadas <strong className="text-[var(--text-primary)]">{selected.length} tarefas</strong>
          {ignored > 0 && <> · {ignored} {ignored === 1 ? "item ficará" : "itens ficarão"} de fora</>}
          {deps > 0 && <> · {deps} {deps === 1 ? "dependência" : "dependências"}</>}.
        </p>
        <dl className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {facts.map(({ icon: Icon, label, value }) => (
            <div key={label} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] px-3 py-2.5">
              <dt className="flex items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                {label}
              </dt>
              <dd className="mt-0.5 text-sm font-semibold tabular-nums text-[var(--text-primary)]">{value}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-4 flex items-start gap-2 rounded-[var(--radius-sm)] bg-[var(--accent-primary-subtle)] px-3 py-2 text-xs text-[var(--text-secondary)]">
          <BellRing className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--accent-primary)]" aria-hidden="true" />
          Lembretes serão agendados automaticamente conforme as preferências de notificação de cada responsável.
        </p>
      </Card>

      <Card className="p-0">
        <ul className="max-h-[45dvh] divide-y divide-[var(--border-subtle)] overflow-y-auto">
          {selected.map((i) => (
            <li key={i.id} className="flex items-center gap-3 px-4 py-2.5">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[var(--state-normal-fg)]" aria-hidden="true" />
              <span className="min-w-0 flex-1 truncate text-sm text-[var(--text-primary)]">{i.data.title}</span>
              {i.data.due_date && (
                <span className="shrink-0 font-mono text-xs text-[var(--text-secondary)]">
                  {formatShortDate(i.data.due_date)}
                  {i.data.due_time ? ` ${formatTime(i.data.due_time)}` : ""}
                </span>
              )}
            </li>
          ))}
        </ul>
      </Card>

      {error && (
        <p role="alert" className="rounded-[var(--radius-sm)] bg-[var(--state-today-bg)] px-3 py-2 text-sm text-[var(--state-today-fg)]">
          {error}
        </p>
      )}

      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-between">
        <Button type="button" variant="ghost" onClick={onBack} disabled={confirming}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Voltar à revisão
        </Button>
        <Button type="button" variant="primary" size="lg" onClick={onConfirm} loading={confirming} disabled={!data.summary.can_confirm}>
          Importar {selected.length} {selected.length === 1 ? "tarefa" : "tarefas"}
        </Button>
      </div>
    </div>
  );
}
