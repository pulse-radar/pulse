import { AlertTriangle, CalendarDays, CheckCircle2, CircleSlash, ListTodo, RotateCcw } from "lucide-react";
import { Link } from "react-router-dom";

import { cn } from "@/shared/lib/cn";
import { Button, Card } from "@/shared/ui";

import type { ImportItemsResponse, ImportJob } from "./types";
import { StatTile } from "./ui";

export interface ImportResultProps {
  job: ImportJob;
  data?: ImportItemsResponse;
  onRestart: () => void;
}

export function ImportResult({ job, data, onRestart }: ImportResultProps) {
  if (job.status === "CANCELLED") {
    return (
      <Card className="mx-auto max-w-xl p-6 text-center">
        <CircleSlash className="mx-auto h-10 w-10 text-[var(--text-muted)]" aria-hidden="true" />
        <h2 className="mt-3 font-[var(--font-display)] text-lg font-bold">Importação cancelada</h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          {job.error_message ?? "Nenhuma tarefa foi criada. O arquivo enviado foi descartado."}
        </p>
        <Button className="mt-5" onClick={onRestart}>
          <RotateCcw className="h-4 w-4" aria-hidden="true" />
          Nova importação
        </Button>
      </Card>
    );
  }

  const r = job.result ?? { created: 0, skipped: 0, failed: 0, dependencies_created: 0, dependencies_failed: 0 };
  const partial = job.status === "COMPLETED_WITH_ERRORS" || r.failed > 0;
  const failedItems = (data?.items ?? []).filter((i) => i.result_status === "FAILED");

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Card className="p-6 text-center">
        <div
          className={cn(
            "mx-auto flex h-14 w-14 items-center justify-center rounded-full",
            partial ? "bg-[var(--state-upcoming-bg)] text-[var(--state-upcoming-fg)]" : "bg-[var(--state-normal-bg)] text-[var(--state-normal-fg)]",
          )}
        >
          {partial ? <AlertTriangle className="h-7 w-7" aria-hidden="true" /> : <CheckCircle2 className="h-7 w-7" aria-hidden="true" />}
        </div>
        <h2 className="mt-4 font-[var(--font-display)] text-xl font-bold text-[var(--text-primary)]" role="status">
          {partial ? "Importação concluída com falhas" : "Importação concluída"}
        </h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          {partial
            ? "Algumas tarefas não puderam ser criadas. As demais já estão no PULSE."
            : "As tarefas já aparecem no dashboard, nos projetos, no Kanban e no calendário."}
        </p>
        <div className="mt-5 grid grid-cols-3 gap-2 text-left">
          <StatTile label="Criadas" value={r.created} tone="ok" />
          <StatTile label="Ignoradas" value={r.skipped} />
          <StatTile label="Com erro" value={r.failed} tone={r.failed ? "danger" : "default"} />
        </div>
        {(r.dependencies_created > 0 || r.dependencies_failed > 0) && (
          <p className="mt-3 text-xs text-[var(--text-muted)]">
            Dependências: {r.dependencies_created} criadas
            {r.dependencies_failed > 0 && `, ${r.dependencies_failed} não puderam ser vinculadas`}.
          </p>
        )}
      </Card>

      {failedItems.length > 0 && (
        <Card className="p-4">
          <h3 className="text-sm font-semibold tracking-normal text-[var(--state-today-fg)]">Não criadas</h3>
          <ul className="mt-2 space-y-2">
            {failedItems.map((i) => (
              <li key={i.id} className="rounded-[var(--radius-sm)] bg-[var(--state-today-bg)] px-3 py-2 text-xs">
                <span className="font-semibold text-[var(--text-primary)]">{i.data.title ?? "Sem título"}</span>
                <span className="block text-[var(--state-today-fg)]">{i.result_error}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <div className="flex flex-col gap-2 sm:flex-row sm:justify-center">
        <Link to="/tasks" className="inline-flex min-h-11 items-center justify-center gap-2 rounded-[var(--radius-sm)] bg-[var(--accent-primary)] px-4 text-sm font-medium text-white hover:bg-[var(--accent-primary-hover)]">
          <ListTodo className="h-4 w-4" aria-hidden="true" />
          Ver tarefas
        </Link>
        <Link to="/calendar" className="inline-flex min-h-11 items-center justify-center gap-2 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface-elevated)] px-4 text-sm font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-hover)]">
          <CalendarDays className="h-4 w-4" aria-hidden="true" />
          Ver no calendário
        </Link>
        <Button type="button" variant="ghost" onClick={onRestart}>
          <RotateCcw className="h-4 w-4" aria-hidden="true" />
          Nova importação
        </Button>
      </div>
    </div>
  );
}
