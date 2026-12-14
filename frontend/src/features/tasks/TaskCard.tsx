import {
  Calendar,
  Check,
  CheckSquare,
  FolderKanban,
  GitBranch,
  Lock,
  Hourglass,
  Repeat,
  ShieldAlert,
} from "lucide-react";
import { motion } from "motion/react";

import { wentToApproval } from "@/features/approvals/api";
import { ApiError } from "@/shared/lib/api-client";
import { cn } from "@/shared/lib/cn";
import { DeadlineBadge, useToast, type DeadlineState, ProgressBar } from "@/shared/ui";

import { useUpdateTask } from "./api";
import type { TaskItem, TaskPriority, TaskStatus } from "./types";

const STATUS_LABELS: Record<TaskStatus, string> = {
  TODO: "A fazer",
  IN_PROGRESS: "Em andamento",
  IN_REVIEW: "Em revisão",
  BLOCKED: "Bloqueada",
  DONE: "Concluído",
  CANCELLED: "Cancelado",
};

const PRIORITY_LABELS: Record<TaskPriority, { label: string; className: string }> = {
  LOW: {
    label: "Baixa",
    className: "text-[var(--text-muted)] bg-[var(--bg-surface-muted)] border-[var(--border-subtle)]",
  },
  MEDIUM: {
    label: "Média",
    className: "text-[var(--text-secondary)] bg-[var(--bg-surface-muted)] border-[var(--border-default)]",
  },
  HIGH: {
    label: "Alta",
    className: "text-[var(--state-tomorrow-fg)] bg-[var(--state-tomorrow-bg)] border-[var(--state-tomorrow-border)]",
  },
  URGENT: {
    label: "Urgente",
    className: "text-[var(--state-today-fg)] bg-[var(--state-today-bg)] border-[var(--state-today-border)]",
  },
};

export function formatDueDate(iso: string | null, hasTime = true): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  // Date-only deadlines are stored at a neutral wall-clock anchor; never show that time.
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "short",
    ...(hasTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  }).format(date);
}

function formatOverdue(seconds: number | null): string | undefined {
  if (!seconds || seconds <= 0) return undefined;
  const hours = Math.floor(seconds / 3600);
  if (hours >= 24) {
    const days = Math.floor(hours / 24);
    return `Atrasada · ${days}d`;
  }
  if (hours >= 1) return `Atrasada · ${hours}h`;
  return "Atrasada";
}

export interface TaskCardProps {
  task: TaskItem;
  onSelect?: (task: TaskItem) => void;
  compact?: boolean;
  hideStatusBadge?: boolean;
  className?: string;
}

export function TaskCard({
  task,
  onSelect,
  compact = false,
  hideStatusBadge = false,
  className,
}: TaskCardProps) {
  const updateTask = useUpdateTask();
  const { toast } = useToast();

  const isDone = task.status === "DONE";
  const isOverdue = task.deadline_state === "OVERDUE";
  const isToday = task.deadline_state === "TODAY";

  const handleToggleDone = (e: React.MouseEvent) => {
    e.stopPropagation();
    const nextStatus: TaskStatus = isDone ? "TODO" : "DONE";
    updateTask.mutate(
      { taskId: task.id, payload: { status: nextStatus, expected_version: task.version } },
      {
        onSuccess: (updated) => {
          if (wentToApproval(task, updated)) {
            toast({ type: "success", title: "Enviada para aprovação do gestor", description: task.title });
            return;
          }
          toast({
            type: "success",
            title: nextStatus === "DONE" ? "Tarefa concluída" : "Tarefa reaberta",
            description: task.title,
          });
        },
        onError: (err) => {
          const message =
            err instanceof ApiError
              ? err.message
              : "Tente novamente em instantes.";
          toast({
            type: "error",
            title: "Não foi possível atualizar a tarefa",
            description: message,
          });
        },
      },
    );
  };

  const formattedDue = formatDueDate(task.due_at, task.due_has_time);
  const priorityMeta = PRIORITY_LABELS[task.priority];
  // Left accent communicates the deadline state at a glance (the badge keeps a non-color cue).
  const accent = isDone
    ? "var(--state-completed-fg)"
    : isOverdue
      ? "var(--state-overdue-fg)"
      : isToday
        ? "var(--state-today-fg)"
        : task.deadline_state === "TOMORROW"
          ? "var(--state-tomorrow-fg)"
          : task.priority === "URGENT" || task.priority === "HIGH"
            ? "var(--accent-primary)"
            : "transparent";

  return (
    <motion.article
      layout
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18 }}
      onClick={() => onSelect?.(task)}
      role={onSelect ? "button" : undefined}
      tabIndex={onSelect ? 0 : undefined}
      onKeyDown={(e) => {
        if (onSelect && (e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          onSelect(task);
        }
      }}
      className={cn(
        "group relative flex items-start gap-3 overflow-hidden rounded-[var(--radius-md)] border p-3.5 pl-4",
        "bg-[var(--bg-surface)]/90 hover:bg-[var(--bg-surface-hover)] pulse-hover-lift",
        onSelect && "cursor-pointer focus-visible:outline-2 focus-visible:outline-[var(--accent-primary)]",
        isOverdue && "border-[var(--state-overdue-border)] shadow-[var(--shadow-sm)]",
        isToday && !isOverdue && "border-[var(--state-today-border)]",
        !isOverdue && !isToday && "border-[var(--border-subtle)]",
        isDone && "opacity-75",
        className,
      )}
    >
      <span
        aria-hidden="true"
        className="absolute inset-y-0 left-0 w-[3px] rounded-r-full"
        style={{ background: accent, boxShadow: accent !== "transparent" ? `0 0 12px ${accent}` : undefined }}
      />
      <button
        type="button"
        onClick={handleToggleDone}
        disabled={updateTask.isPending}
        aria-label={isDone ? `Reabrir tarefa ${task.title}` : `Concluir tarefa ${task.title}`}
        className={cn(
          "mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2 transition-all cursor-pointer",
          "focus-visible:outline-2 focus-visible:outline-[var(--accent-primary)]",
          isDone
            ? "border-[var(--state-completed-fg)] bg-[var(--state-completed-fg)] text-white shadow-[0_0_14px_var(--state-completed-border)] pulse-check-pop"
            : "border-[var(--border-strong)] hover:scale-110 hover:border-[var(--accent-primary)] hover:bg-[var(--accent-primary-subtle)]",
        )}
      >
        {isDone ? (
          <Check className="h-3.5 w-3.5" aria-hidden="true" />
        ) : (
          <Check className="h-3 w-3 text-[var(--accent-primary)] opacity-0 transition-opacity group-hover:opacity-40" aria-hidden="true" />
        )}
      </button>

      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h3
            className={cn(
              "text-sm font-semibold text-[var(--text-primary)] leading-snug",
              isDone && "line-through text-[var(--text-muted)]",
            )}
          >
            {task.title}
          </h3>

          {task.deadline_state !== "NO_DUE_DATE" && (
            <DeadlineBadge
              state={task.deadline_state as DeadlineState}
              labelOverride={isOverdue ? formatOverdue(task.overdue_seconds) : undefined}
            />
          )}
        </div>

        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-[var(--text-secondary)]">
          {formattedDue && (
            <span
              className={cn(
                "inline-flex items-center gap-1 font-mono font-medium",
                isOverdue && "text-[var(--state-overdue-fg)]",
                isToday && "text-[var(--state-today-fg)]",
              )}
            >
              <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
              {formattedDue}
            </span>
          )}

          {task.approval_status === "PENDING" && (
            <span className="inline-flex items-center gap-1 rounded-[var(--radius-xs)] bg-[var(--accent-primary-subtle)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--accent-primary)]">
              <Hourglass className="h-3 w-3" aria-hidden="true" />
              Aguardando aprovação
            </span>
          )}

          {task.recurrence && (
            <span
              className="inline-flex items-center gap-1 text-[var(--accent-primary)]"
              title={task.recurrence_label ?? "Tarefa recorrente"}
            >
              <Repeat className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="sr-only">{task.recurrence_label ?? "Tarefa recorrente"}</span>
            </span>
          )}

          <span
            className={cn(
              "inline-flex items-center rounded-[var(--radius-xs)] border px-1.5 py-0.5 text-[11px] font-medium",
              priorityMeta.className,
            )}
          >
            {priorityMeta.label}
          </span>

          {!hideStatusBadge && (
            <span className="rounded-[var(--radius-xs)] bg-[var(--bg-surface-muted)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
              {STATUS_LABELS[task.status]}
            </span>
          )}

          {!compact && task.project && (
            <span
              className="inline-flex max-w-full items-center gap-1.5 rounded-md border px-2 py-1 text-xs font-semibold"
              style={{
                color: task.project.color,
                borderColor: `color-mix(in srgb, ${task.project.color} 38%, transparent)`,
                backgroundColor: `color-mix(in srgb, ${task.project.color} 10%, transparent)`,
              }}
              title={`Projeto: ${task.project.name}`}
            >
              <FolderKanban className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="truncate max-w-[200px]">{task.project.name}</span>
            </span>
          )}

          {task.assignee && (
            <span className="inline-flex items-center gap-1.5 text-[var(--text-secondary)]" title={`Responsável: ${task.assignee.full_name}`}>
              <span
                aria-hidden="true"
                className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-[image:var(--accent-gradient)] text-[9px] font-bold text-white"
              >
                {task.assignee.full_name
                  .split(" ")
                  .filter(Boolean)
                  .map((n) => n[0])
                  .slice(0, 2)
                  .join("")
                  .toUpperCase()}
              </span>
              <span className="truncate max-w-[130px]">{task.assignee.full_name}</span>
            </span>
          )}

          {task.checklist_total > 0 && (
            <span
              className={cn(
                "inline-flex items-center gap-1 font-mono text-[11px]",
                task.checklist_completed === task.checklist_total
                  ? "text-[var(--state-completed-fg)]"
                  : "text-[var(--text-secondary)]",
              )}
              title="Progresso do checklist"
            >
              <CheckSquare className="h-3.5 w-3.5" aria-hidden="true" />
              {task.checklist_completed} de {task.checklist_total}
            </span>
          )}

          {(task.is_blocked_by_dependencies || task.blocking_count > 0) && (
            <span
              className={cn(
                "inline-flex items-center gap-1 text-[11px] font-medium",
                task.is_blocked_by_dependencies
                  ? "text-[var(--state-overdue-fg)]"
                  : "text-[var(--text-muted)]",
              )}
              title={
                task.is_blocked_by_dependencies
                  ? "Bloqueada por outra tarefa"
                  : `Bloqueia ${task.blocking_count} tarefa(s)`
              }
            >
              {task.is_blocked_by_dependencies ? (
                <Lock className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <GitBranch className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {task.is_blocked_by_dependencies
                ? `Bloqueada (${task.blocked_by_count})`
                : `Bloqueia ${task.blocking_count}`}
            </span>
          )}

          {!compact && task.risk_score >= 60 && !isDone && (
            <span
              className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-[var(--state-overdue-fg)]"
              title="Score calculado pelo Motor de Risco"
            >
              <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
              RISCO {task.risk_score}%
            </span>
          )}
        </div>

        {task.checklist_total > 0 && (
          <ProgressBar
            className="mt-2.5"
            size="sm"
            showValue
            value={task.progress_percent ?? Math.round((100 * task.checklist_completed) / task.checklist_total)}
            label={`Progresso de ${task.title}`}
          />
        )}

        {(task.labels.length > 0 || task.participants.length > 0) && (
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
            {task.labels.length > 0 ? (
              <div className="flex flex-wrap items-center gap-1">
                {task.labels.slice(0, 3).map((lbl) => (
                  <span
                    key={lbl.id}
                    className="inline-flex items-center gap-1 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] px-2 py-0.5 text-[10px] font-medium text-[var(--text-secondary)]"
                  >
                    <span
                      className="h-1.5 w-1.5 rounded-full"
                      style={{ backgroundColor: lbl.color }}
                      aria-hidden="true"
                    />
                    {lbl.name}
                  </span>
                ))}
                {task.labels.length > 3 && (
                  <span className="text-[10px] text-[var(--text-muted)]">
                    +{task.labels.length - 3}
                  </span>
                )}
              </div>
            ) : (
              <span />
            )}

            {task.participants.length > 0 && (
              <div className="flex -space-x-1.5" title="Participantes">
                {task.participants.slice(0, 3).map((p) => (
                  <span
                    key={p.user_id}
                    title={p.full_name}
                    className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-[var(--bg-surface)] bg-[var(--accent-primary-subtle)] text-[9px] font-semibold text-[var(--accent-primary)]"
                  >
                    {p.full_name
                      .split(" ")
                      .map((n) => n[0])
                      .slice(0, 2)
                      .join("")
                      .toUpperCase()}
                  </span>
                ))}
                {task.participants.length > 3 && (
                  <span className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-[var(--bg-surface)] bg-[var(--bg-surface-muted)] text-[9px] font-semibold text-[var(--text-muted)]">
                    +{task.participants.length - 3}
                  </span>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </motion.article>
  );
}

