import { useState } from "react";
import {
  AlertOctagon,
  CalendarClock,
  CheckCircle2,
  Clock,
  Flame,
  FolderKanban,
  Plus,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { useNavigate, useOutletContext } from "react-router-dom";

import { useDashboardSummary } from "@/features/dashboard/api";
import { TaskCard } from "@/features/tasks/TaskCard";
import { TaskDetailDrawer } from "@/features/tasks/TaskDetailDrawer";
import type { TaskItem, TaskStatus } from "@/features/tasks/types";
import { cn } from "@/shared/lib/cn";
import { Button, Card, EmptyState, Skeleton } from "@/shared/ui";

const STATUS_NAMES: Record<TaskStatus, string> = {
  TODO: "A fazer",
  IN_PROGRESS: "Em andamento",
  IN_REVIEW: "Em revisão",
  BLOCKED: "Bloqueada",
  DONE: "Concluído",
  CANCELLED: "Cancelado",
};

const ACTIVITY_LABELS: Record<string, string> = {
  TASK_CREATED: "criou a tarefa",
  TASK_UPDATED: "atualizou a tarefa",
  TASK_DELETED: "removeu uma tarefa",
  PROJECT_CREATED: "criou o projeto",
};

export function DashboardPage() {
  const navigate = useNavigate();
  const { openCreateTask } = useOutletContext<{ openCreateTask: () => void }>();
  const summary = useDashboardSummary();
  const [selectedTask, setSelectedTask] = useState<TaskItem | null>(null);

  if (summary.isLoading) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full rounded-[var(--radius-lg)]" />
          ))}
        </div>
        <div className="grid gap-5 lg:grid-cols-2">
          <Skeleton className="h-64 w-full rounded-[var(--radius-lg)]" />
          <Skeleton className="h-64 w-full rounded-[var(--radius-lg)]" />
        </div>
      </div>
    );
  }

  if (summary.isError || !summary.data) {
    return (
      <EmptyState
        icon={<ShieldAlert className="h-5 w-5" aria-hidden="true" />}
        title="Não conseguimos carregar o Dashboard"
        description="Verifique sua conexão com o servidor e tente novamente."
        action={
          <Button type="button" variant="secondary" onClick={() => void summary.refetch()}>
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            <span>Tentar novamente</span>
          </Button>
        }
      />
    );
  }

  const {
    counts,
    overdue_tasks,
    today_tasks,
    upcoming_tasks,
    priority_tasks,
    status_distribution,
    projects_summary,
    recent_activities,
  } = summary.data;

  const kpis = [
    {
      label: "Atrasadas",
      value: counts.overdue,
      icon: AlertOctagon,
      tone:
        counts.overdue > 0
          ? "border-[var(--state-overdue-border)] bg-[var(--state-overdue-bg)] text-[var(--state-overdue-fg)] pulse-animate-overdue"
          : "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)]",
    },
    {
      label: "Para Hoje",
      value: counts.today,
      icon: Flame,
      tone:
        counts.today > 0
          ? "border-[var(--state-today-border)] bg-[var(--state-today-bg)] text-[var(--state-today-fg)] pulse-animate-today"
          : "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)]",
    },
    {
      label: "Amanhã",
      value: counts.tomorrow,
      icon: Clock,
      tone: "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--state-tomorrow-fg)]",
    },
    {
      label: "Próximos 7 dias",
      value: counts.next_7_days,
      icon: CalendarClock,
      tone: "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--state-upcoming-fg)]",
    },
    {
      label: "Em risco",
      value: counts.at_risk,
      icon: ShieldAlert,
      tone:
        counts.at_risk > 0
          ? "border-[var(--state-overdue-border)] bg-[var(--bg-surface)] text-[var(--state-overdue-fg)]"
          : "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)]",
    },
  ];

  const isEmptyWorkspace = counts.total_open === 0 && counts.completed_total === 0;

  return (
    <div className="space-y-6">
      {/* KPI Strip */}
      <section aria-label="Indicadores operacionais" className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {kpis.map(({ label, value, icon: Icon, tone }) => (
          <div
            key={label}
            className={cn(
              "flex flex-col justify-between rounded-[var(--radius-lg)] border p-4 shadow-[var(--shadow-xs)] transition-colors",
              tone,
            )}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-wide opacity-90">
                {label}
              </span>
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            </div>
            <p className="mt-3 font-mono text-2xl font-bold tracking-tight sm:text-3xl">
              {value}
            </p>
          </div>
        ))}
      </section>

      {isEmptyWorkspace ? (
        <EmptyState
          icon={<CheckCircle2 className="h-5 w-5" aria-hidden="true" />}
          title="Seu espaço de trabalho está pronto"
          description="Crie sua primeira tarefa para acompanhar prazos, prioridades e risco operacional em tempo real."
          action={
            <Button type="button" variant="primary" onClick={openCreateTask}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>Criar primeira tarefa</span>
            </Button>
          }
        />
      ) : (
        <>
          {/* Overdue & Today */}
          <section className="grid gap-5 lg:grid-cols-2">
            <Card elevated>
              <div className="flex items-center justify-between gap-2">
                <h2 className="flex items-center gap-2 text-base font-bold text-[var(--state-overdue-fg)]">
                  <AlertOctagon className="h-4 w-4" aria-hidden="true" />
                  <span>Atrasadas ({counts.overdue})</span>
                </h2>
                <Button variant="ghost" size="sm" onClick={() => navigate("/tasks")}>
                  Ver todas
                </Button>
              </div>
              <div className="mt-4 space-y-2.5">
                {overdue_tasks.length === 0 ? (
                  <p className="rounded-[var(--radius-md)] bg-[var(--bg-surface-muted)] px-4 py-6 text-center text-sm text-[var(--text-secondary)]">
                    Nenhuma tarefa atrasada no momento.
                  </p>
                ) : (
                  overdue_tasks.map((task) => (
                    <TaskCard key={task.id} task={task} onSelect={setSelectedTask} />
                  ))
                )}
              </div>
            </Card>

            <Card elevated>
              <div className="flex items-center justify-between gap-2">
                <h2 className="flex items-center gap-2 text-base font-bold text-[var(--state-today-fg)]">
                  <Flame className="h-4 w-4" aria-hidden="true" />
                  <span>Para Hoje ({counts.today})</span>
                </h2>
                <Button variant="ghost" size="sm" onClick={openCreateTask}>
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Nova</span>
                </Button>
              </div>
              <div className="mt-4 space-y-2.5">
                {today_tasks.length === 0 ? (
                  <p className="rounded-[var(--radius-md)] bg-[var(--bg-surface-muted)] px-4 py-6 text-center text-sm text-[var(--text-secondary)]">
                    Nenhuma tarefa vencendo hoje.
                  </p>
                ) : (
                  today_tasks.map((task) => (
                    <TaskCard key={task.id} task={task} onSelect={setSelectedTask} />
                  ))
                )}
              </div>
            </Card>
          </section>

          {/* Priority/Risk & Upcoming */}
          <section className="grid gap-5 lg:grid-cols-2">
            <Card>
              <h2 className="flex items-center gap-2 text-base font-bold">
                <ShieldAlert className="h-4 w-4 text-[var(--state-tomorrow-fg)]" aria-hidden="true" />
                <span>Prioritárias & Em Risco</span>
              </h2>
              <div className="mt-4 space-y-2.5">
                {priority_tasks.length === 0 ? (
                  <p className="rounded-[var(--radius-md)] bg-[var(--bg-surface-muted)] px-4 py-6 text-center text-sm text-[var(--text-secondary)]">
                    Nenhuma tarefa crítica no momento.
                  </p>
                ) : (
                  priority_tasks.map((task) => (
                    <TaskCard key={task.id} task={task} onSelect={setSelectedTask} />
                  ))
                )}
              </div>
            </Card>

            <Card>
              <h2 className="flex items-center gap-2 text-base font-bold">
                <CalendarClock className="h-4 w-4 text-[var(--state-upcoming-fg)]" aria-hidden="true" />
                <span>Próximos Vencimentos (7 dias)</span>
              </h2>
              <div className="mt-4 space-y-2.5">
                {upcoming_tasks.length === 0 ? (
                  <p className="rounded-[var(--radius-md)] bg-[var(--bg-surface-muted)] px-4 py-6 text-center text-sm text-[var(--text-secondary)]">
                    Sem vencimentos previstos para os próximos 7 dias.
                  </p>
                ) : (
                  upcoming_tasks.map((task) => (
                    <TaskCard key={task.id} task={task} onSelect={setSelectedTask} />
                  ))
                )}
              </div>
            </Card>
          </section>

          {/* Projects, Status Distribution & Recent Activity */}
          <section className="grid gap-5 lg:grid-cols-3">
            <Card>
              <div className="flex items-center justify-between gap-2">
                <h2 className="flex items-center gap-2 text-base font-bold">
                  <FolderKanban className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
                  <span>Projetos</span>
                </h2>
                <Button variant="ghost" size="sm" onClick={() => navigate("/projects")}>
                  Abrir
                </Button>
              </div>
              <div className="mt-4 space-y-2">
                {projects_summary.length === 0 ? (
                  <p className="text-sm text-[var(--text-secondary)]">
                    Nenhum projeto criado ainda.
                  </p>
                ) : (
                  projects_summary.map((proj) => (
                    <button
                      key={proj.id}
                      type="button"
                      onClick={() => navigate(`/tasks?project_id=${proj.id}`)}
                      className="flex w-full items-center justify-between gap-3 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] px-3 py-2.5 text-left hover:bg-[var(--bg-surface-hover)] cursor-pointer"
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <span
                          className="h-2.5 w-2.5 shrink-0 rounded-full"
                          style={{ backgroundColor: proj.color }}
                        />
                        <span className="truncate text-sm font-medium">{proj.name}</span>
                      </span>
                      <span className="shrink-0 font-mono text-xs text-[var(--text-secondary)]">
                        {proj.open_tasks} abertas
                        {proj.overdue_tasks > 0 && (
                          <span className="ml-1.5 text-[var(--state-overdue-fg)]">
                            · {proj.overdue_tasks} atr.
                          </span>
                        )}
                      </span>
                    </button>
                  ))
                )}
              </div>
            </Card>

            <Card>
              <h2 className="text-base font-bold">Distribuição por Status</h2>
              <div className="mt-4 space-y-2.5">
                {status_distribution.map((item) => (
                  <div
                    key={item.status}
                    className="flex items-center justify-between rounded-[var(--radius-sm)] bg-[var(--bg-surface-muted)] px-3 py-2 text-sm"
                  >
                    <span className="text-[var(--text-secondary)]">
                      {STATUS_NAMES[item.status]}
                    </span>
                    <span className="font-mono font-semibold">{item.count}</span>
                  </div>
                ))}
              </div>
            </Card>

            <Card>
              <h2 className="text-base font-bold">Atividades Recentes</h2>
              <div className="mt-4 space-y-2.5">
                {recent_activities.length === 0 ? (
                  <p className="text-sm text-[var(--text-secondary)]">
                    Nenhuma atividade registrada ainda.
                  </p>
                ) : (
                  recent_activities.map((act) => {
                    const label = ACTIVITY_LABELS[act.action] ?? act.action.toLowerCase();
                    const title =
                      typeof act.metadata_json?.title === "string"
                        ? act.metadata_json.title
                        : typeof act.metadata_json?.name === "string"
                          ? act.metadata_json.name
                          : "";
                    return (
                      <div
                        key={act.id}
                        className="border-b border-[var(--border-subtle)] pb-2.5 last:border-none last:pb-0"
                      >
                        <p className="text-xs text-[var(--text-primary)]">
                          <span className="font-semibold">{act.actor_name ?? "Sistema"}</span>{" "}
                          {label}{" "}
                          {title && <span className="font-medium">"{title}"</span>}
                        </p>
                        <p className="mt-0.5 font-mono text-[11px] text-[var(--text-muted)]">
                          {new Intl.DateTimeFormat("pt-BR", {
                            dateStyle: "short",
                            timeStyle: "short",
                          }).format(new Date(act.created_at))}
                        </p>
                      </div>
                    );
                  })
                )}
              </div>
            </Card>
          </section>
        </>
      )}

      <TaskDetailDrawer task={selectedTask} onClose={() => setSelectedTask(null)} />
    </div>
  );
}

