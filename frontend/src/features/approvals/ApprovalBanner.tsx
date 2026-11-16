import { Check, Hourglass, Undo2 } from "lucide-react";
import { useState } from "react";

import type { TaskItem } from "@/features/tasks/types";
import { ApiError } from "@/shared/lib/api-client";
import { Button, useToast } from "@/shared/ui";

import { useDecideApproval } from "./api";

const when = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";

/** Approval state of a task; managers approve or send it back from here. */
export function ApprovalBanner({
  task,
  isManager,
  requesterName,
  compact = false,
}: {
  task: TaskItem;
  isManager: boolean;
  requesterName?: string | null;
  compact?: boolean;
}) {
  const { toast } = useToast();
  const decide = useDecideApproval();
  const [rejecting, setRejecting] = useState(false);
  const [note, setNote] = useState("");

  if (task.approval_status === "REJECTED" && !compact) {
    return (
      <div className="rounded-[var(--radius-md)] border border-[var(--state-today-border,var(--border-subtle))] bg-[var(--state-today-bg)] px-3 py-2.5 text-sm text-[var(--state-today-fg)]">
        <p className="flex items-center gap-1.5 font-semibold">
          <Undo2 className="h-4 w-4" aria-hidden="true" />
          Devolvida pelo gestor
        </p>
        {task.approval_note && <p className="mt-0.5 text-[var(--text-secondary)]">{task.approval_note}</p>}
      </div>
    );
  }
  if (task.approval_status !== "PENDING") return null;

  const run = (approve: boolean) =>
    decide.mutate(
      { taskId: task.id, approve, note: approve ? null : note.trim() || null },
      {
        onSuccess: () => {
          setRejecting(false);
          setNote("");
          toast({ type: "success", title: approve ? "Tarefa aprovada e concluída" : "Tarefa devolvida para ajustes", description: task.title });
        },
        onError: (err) =>
          toast({ type: "error", title: "Não foi possível registrar", description: err instanceof ApiError ? err.message : "Tente novamente." }),
      },
    );

  return (
    <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--accent-primary-subtle)] px-3 py-2.5">
      <p className="flex items-center gap-1.5 text-sm font-semibold text-[var(--accent-primary)]">
        <Hourglass className="h-4 w-4" aria-hidden="true" />
        Aguardando aprovação do gestor
      </p>
      {!compact && (
        <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
          {requesterName ? `${requesterName} concluiu` : "Concluída"} em {when(task.approval_requested_at)}.
        </p>
      )}
      {isManager && !rejecting && (
        <div className="mt-2 flex flex-wrap gap-2">
          <Button type="button" size="sm" loading={decide.isPending && decide.variables?.approve} onClick={() => run(true)}>
            <Check className="h-4 w-4" aria-hidden="true" />
            Aprovar
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => setRejecting(true)}>
            <Undo2 className="h-4 w-4" aria-hidden="true" />
            Devolver
          </Button>
        </div>
      )}
      {isManager && rejecting && (
        <div className="mt-2 space-y-2">
          <label className="block text-xs font-medium text-[var(--text-secondary)]" htmlFor={`reject-${task.id}`}>
            O que precisa ajustar?
          </label>
          <textarea
            id={`reject-${task.id}`}
            rows={2}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={1000}
            placeholder="Ex.: falta anexar o comprovante"
            className="w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 py-2 text-sm text-[var(--text-primary)]"
          />
          <div className="flex justify-end gap-2">
            <Button type="button" size="sm" variant="ghost" onClick={() => setRejecting(false)}>
              Cancelar
            </Button>
            <Button type="button" size="sm" loading={decide.isPending && decide.variables?.approve === false} onClick={() => run(false)}>
              Devolver para ajustes
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
