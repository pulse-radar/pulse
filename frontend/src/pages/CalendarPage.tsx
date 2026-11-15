import {
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Clock,
  Plus,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { useMemo, useState } from "react";

import { useAuth } from "@/features/auth/AuthProvider";
import { useCalendarEvents, useOperationalDigest } from "@/features/notifications/api";
import {
  useCreateTask,
  useOrganizationMembers,
  useProjects,
} from "@/features/tasks/api";
import { TaskCard } from "@/features/tasks/TaskCard";
import { TaskDetailDrawer } from "@/features/tasks/TaskDetailDrawer";
import type { TaskItem, TaskPriority, TaskStatus } from "@/features/tasks/types";
import { useTeams } from "@/features/teams/api";
import { ApiError } from "@/shared/lib/api-client";
import { cn } from "@/shared/lib/cn";
import { Button, Card, DeadlineBadge, EmptyState, Skeleton, useToast, type DeadlineState } from "@/shared/ui";

type CalendarView = "month" | "week" | "day" | "agenda";

const WEEKDAYS_PT = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"];

function toDateKey(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function getMonthGridRange(anchor: Date): { start: Date; end: Date; days: Date[] } {
  const first = new Date(anchor.getFullYear(), anchor.getMonth(), 1);
  const start = new Date(first);
  start.setDate(first.getDate() - first.getDay());
  start.setHours(0, 0, 0, 0);

  const days: Date[] = [];
  for (let i = 0; i < 42; i++) {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    days.push(d);
  }
  const end = new Date(days[days.length - 1]);
  end.setHours(23, 59, 59, 999);
  return { start, end, days };
}

function getWeekRange(anchor: Date): { start: Date; end: Date; days: Date[] } {
  const start = new Date(anchor);
  start.setDate(anchor.getDate() - anchor.getDay());
  start.setHours(0, 0, 0, 0);
  const days: Date[] = [];
  for (let i = 0; i < 7; i++) {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    days.push(d);
  }
  const end = new Date(days[6]);
  end.setHours(23, 59, 59, 999);
  return { start, end, days };
}

function formatTime(iso: string): string {
  return new Intl.DateTimeFormat("pt-BR", {
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
}

export function CalendarPage() {
  const { organization } = useAuth();
  const canWrite = (organization?.role ?? "MEMBER") !== "VIEWER";
  const { toast } = useToast();

  const [view, setView] = useState<CalendarView>(() =>
    typeof window !== "undefined" && window.innerWidth < 768 ? "agenda" : "month",
  );
  const [anchor, setAnchor] = useState<Date>(() => new Date());
  const [selectedTask, setSelectedTask] = useState<TaskItem | null>(null);

  const [projectFilter, setProjectFilter] = useState("");
  const [teamFilter, setTeamFilter] = useState("");
  const [assigneeFilter, setAssigneeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<TaskStatus | "">("");
  const [priorityFilter, setPriorityFilter] = useState<TaskPriority | "">("");

  const [digestPeriod, setDigestPeriod] = useState<"daily" | "weekly">("daily");
  const [quickDateKey, setQuickDateKey] = useState<string | null>(null);
  const [quickTitle, setQuickTitle] = useState("");

  const projects = useProjects();
  const teams = useTeams();
  const members = useOrganizationMembers();
  const createTask = useCreateTask();
  const digestQuery = useOperationalDigest(digestPeriod);

  const range = useMemo(() => {
    if (view === "week") return getWeekRange(anchor);
    if (view === "day") {
      const start = new Date(anchor);
      start.setHours(0, 0, 0, 0);
      const end = new Date(anchor);
      end.setHours(23, 59, 59, 999);
      return { start, end, days: [start] };
    }
    return getMonthGridRange(anchor);
  }, [view, anchor]);

  const eventsQuery = useCalendarEvents({
    start: range.start.toISOString(),
    end: range.end.toISOString(),
    project_id: projectFilter || undefined,
    team_id: teamFilter || undefined,
    assignee_id: assigneeFilter || undefined,
    status: statusFilter,
    priority: priorityFilter,
    include_overdue: true,
  });

  const eventsByDay = useMemo(() => {
    const map = new Map<string, TaskItem[]>();
    for (const item of eventsQuery.data ?? []) {
      const refIso = item.due_at ?? item.start_at;
      if (!refIso) continue;
      const key = toDateKey(new Date(refIso));
      const list = map.get(key) ?? [];
      list.push(item);
      map.set(key, list);
    }
    return map;
  }, [eventsQuery.data]);

  const shiftPeriod = (dir: -1 | 1) => {
    const next = new Date(anchor);
    if (view === "month" || view === "agenda") {
      next.setMonth(anchor.getMonth() + dir);
    } else if (view === "week") {
      next.setDate(anchor.getDate() + dir * 7);
    } else {
      next.setDate(anchor.getDate() + dir);
    }
    setAnchor(next);
  };

  const periodTitle = useMemo(() => {
    if (view === "day") {
      return new Intl.DateTimeFormat("pt-BR", {
        weekday: "long",
        day: "2-digit",
        month: "long",
        year: "numeric",
      }).format(anchor);
    }
    return new Intl.DateTimeFormat("pt-BR", {
      month: "long",
      year: "numeric",
    }).format(anchor);
  }, [anchor, view]);

  const handleQuickCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!quickDateKey || quickTitle.trim().length < 2) return;
    const dueIso = new Date(`${quickDateKey}T12:00:00`).toISOString();
    createTask.mutate(
      {
        title: quickTitle.trim(),
        due_at: dueIso,
        due_has_time: false,
        project_id: projectFilter || null,
      },
      {
        onSuccess: () => {
          toast({ type: "success", title: "Tarefa agendada", description: quickTitle.trim() });
          setQuickTitle("");
          setQuickDateKey(null);
        },
        onError: (err) => {
          toast({
            type: "error",
            title: "Erro ao agendar tarefa",
            description: err instanceof ApiError ? err.message : "Tente novamente.",
          });
        },
      },
    );
  };

  const todayKey = toDateKey(new Date());
  const selectClass =
    "h-8 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2 text-xs text-[var(--text-primary)]";

  return (
    <div className="space-y-5">
      {/* Toolbar */}
      <Card className="p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Button type="button" variant="secondary" size="sm" onClick={() => shiftPeriod(-1)} aria-label="Período anterior">
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <Button type="button" variant="secondary" size="sm" onClick={() => setAnchor(new Date())}>
              Hoje
            </Button>
            <Button type="button" variant="secondary" size="sm" onClick={() => shiftPeriod(1)} aria-label="Próximo período">
              <ChevronRight className="h-4 w-4" />
            </Button>
            <h2 className="ml-2 text-sm sm:text-base font-semibold capitalize text-[var(--text-primary)]">
              {periodTitle}
            </h2>
          </div>

          <div className="inline-flex rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface-muted)] p-0.5">
            {(
              [
                { id: "month", label: "Mês" },
                { id: "week", label: "Semana" },
                { id: "day", label: "Dia" },
                { id: "agenda", label: "Agenda" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setView(opt.id)}
                className={cn(
                  "rounded-[var(--radius-xs)] px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer",
                  view === opt.id
                    ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]",
                )}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select value={projectFilter} onChange={(e) => setProjectFilter(e.target.value)} className={selectClass} aria-label="Filtrar por projeto">
            <option value="">Todos projetos</option>
            {projects.data?.items.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
          <select value={teamFilter} onChange={(e) => setTeamFilter(e.target.value)} className={selectClass} aria-label="Filtrar por equipe">
            <option value="">Todas equipes</option>
            {teams.data?.map((tm) => (
              <option key={tm.id} value={tm.id}>{tm.name}</option>
            ))}
          </select>
          <select value={assigneeFilter} onChange={(e) => setAssigneeFilter(e.target.value)} className={selectClass} aria-label="Filtrar por responsável">
            <option value="">Todos responsáveis</option>
            {members.data?.map((m) => (
              <option key={m.user_id} value={m.user_id}>{m.full_name}</option>
            ))}
          </select>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value as TaskStatus | "")} className={selectClass} aria-label="Filtrar por status">
            <option value="">Todos status</option>
            <option value="TODO">A fazer</option>
            <option value="IN_PROGRESS">Em andamento</option>
            <option value="IN_REVIEW">Em revisão</option>
            <option value="BLOCKED">Bloqueada</option>
            <option value="DONE">Concluída</option>
          </select>
          <select value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value as TaskPriority | "")} className={selectClass} aria-label="Filtrar por prioridade">
            <option value="">Todas prioridades</option>
            <option value="URGENT">Urgente</option>
            <option value="HIGH">Alta</option>
            <option value="MEDIUM">Média</option>
            <option value="LOW">Baixa</option>
          </select>
        </div>
      </Card>

      {/* Quick Create on Selected Date */}
      {quickDateKey && canWrite && (
        <Card className="p-3.5">
          <form onSubmit={handleQuickCreate} className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-[var(--text-secondary)]">
              Agendar para {quickDateKey}:
            </span>
            <input
              type="text"
              value={quickTitle}
              onChange={(e) => setQuickTitle(e.target.value)}
              placeholder="Título da tarefa..."
              autoFocus
              className="h-8 flex-1 min-w-[180px] rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--text-primary)]"
            />
            <Button type="button" variant="ghost" size="sm" onClick={() => setQuickDateKey(null)}>
              Cancelar
            </Button>
            <Button type="submit" size="sm" loading={createTask.isPending}>
              Criar
            </Button>
          </form>
        </Card>
      )}

      {/* Main Calendar View */}
      {eventsQuery.isLoading ? (
        <Skeleton className="h-96" />
      ) : eventsQuery.isError ? (
        <Card className="p-6">
          <EmptyState
            icon={<ShieldAlert className="h-5 w-5" />}
            title="Erro ao carregar calendário"
            description="Não foi possível buscar os eventos de prazo."
            action={
              <Button variant="secondary" size="sm" onClick={() => void eventsQuery.refetch()}>
                <RefreshCw className="h-4 w-4" />
                Tentar novamente
              </Button>
            }
          />
        </Card>
      ) : view === "month" ? (
        <Card className="overflow-hidden">
          <div className="grid grid-cols-7 border-b border-[var(--border-subtle)] bg-[var(--bg-surface-muted)]">
            {WEEKDAYS_PT.map((wd) => (
              <div key={wd} className="px-2 py-2 text-center text-xs font-semibold text-[var(--text-muted)]">
                {wd}
              </div>
            ))}
          </div>
          <div className="grid grid-cols-7 divide-x divide-y divide-[var(--border-subtle)]">
            {range.days.map((day) => {
              const key = toDateKey(day);
              const inMonth = day.getMonth() === anchor.getMonth();
              const isToday = key === todayKey;
              const dayTasks = eventsByDay.get(key) ?? [];

              return (
                <div
                  key={key}
                  className={cn(
                    "min-h-[104px] p-1.5 transition-colors",
                    !inMonth && "bg-[var(--bg-surface-muted)]/40 opacity-60",
                    isToday && "bg-[var(--accent-primary-subtle)]/20",
                  )}
                >
                  <div className="mb-1 flex items-center justify-between">
                    <span
                      className={cn(
                        "inline-flex h-6 w-6 items-center justify-center rounded-full font-mono text-xs font-semibold",
                        isToday
                          ? "bg-[var(--accent-primary)] text-white"
                          : "text-[var(--text-secondary)]",
                      )}
                    >
                      {day.getDate()}
                    </span>
                    {canWrite && (
                      <button
                        type="button"
                        onClick={() => setQuickDateKey(key)}
                        aria-label={`Criar tarefa em ${key}`}
                        className="rounded p-0.5 text-[var(--text-muted)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)] cursor-pointer"
                      >
                        <Plus className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>

                  <div className="space-y-1">
                    {dayTasks.slice(0, 3).map((t) => {
                      const isDone = t.status === "DONE";
                      const isOverdue = t.deadline_state === "OVERDUE";
                      return (
                        <button
                          key={t.id}
                          type="button"
                          onClick={() => setSelectedTask(t)}
                          className={cn(
                            "w-full truncate rounded px-1.5 py-0.5 text-left text-[11px] font-medium transition-colors cursor-pointer",
                            isDone
                              ? "bg-[var(--bg-surface-muted)] text-[var(--text-muted)] line-through"
                              : isOverdue
                                ? "bg-[var(--state-overdue-bg)] text-[var(--state-overdue-fg)]"
                                : "bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]",
                          )}
                        >
                          {t.due_has_time && t.due_at ? `${formatTime(t.due_at)} ` : ""}
                          {t.title}
                        </button>
                      );
                    })}
                    {dayTasks.length > 3 && (
                      <button
                        type="button"
                        onClick={() => {
                          setAnchor(day);
                          setView("day");
                        }}
                        className="w-full text-left px-1 text-[10px] font-medium text-[var(--text-muted)] hover:underline cursor-pointer"
                      >
                        +{dayTasks.length - 3} mais
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      ) : view === "week" ? (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-7">
          {range.days.map((day) => {
            const key = toDateKey(day);
            const dayTasks = eventsByDay.get(key) ?? [];
            const isToday = key === todayKey;
            return (
              <Card
                key={key}
                className={cn("p-3 space-y-2", isToday && "border-[var(--accent-primary)]")}
              >
                <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
                  <span className="text-xs font-semibold text-[var(--text-primary)]">
                    {WEEKDAYS_PT[day.getDay()]} {day.getDate()}
                  </span>
                  {canWrite && (
                    <button
                      type="button"
                      onClick={() => setQuickDateKey(key)}
                      className="text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                    >
                      <Plus className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
                <div className="space-y-1.5">
                  {dayTasks.map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setSelectedTask(t)}
                      className="w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)]/60 p-2 text-left text-xs hover:bg-[var(--bg-surface-hover)] cursor-pointer"
                    >
                      <p className={cn("font-semibold truncate", t.status === "DONE" && "line-through text-[var(--text-muted)]")}>
                        {t.title}
                      </p>
                      <p className="mt-0.5 flex items-center gap-1 text-[10px] text-[var(--text-muted)]">
                        <Clock className="h-3 w-3" />
                        {t.due_has_time && t.due_at ? formatTime(t.due_at) : "Dia todo"}
                      </p>
                    </button>
                  ))}
                  {dayTasks.length === 0 && (
                    <p className="py-4 text-center text-[11px] text-[var(--text-muted)]">Livre</p>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      ) : view === "day" ? (
        <Card className="p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[var(--text-primary)]">
              Agenda do dia ({(eventsByDay.get(toDateKey(anchor)) ?? []).length} tarefa(s))
            </h3>
            {canWrite && (
              <Button size="sm" variant="secondary" onClick={() => setQuickDateKey(toDateKey(anchor))}>
                <Plus className="h-4 w-4" />
                Agendar neste dia
              </Button>
            )}
          </div>
          {(eventsByDay.get(toDateKey(anchor)) ?? []).length === 0 ? (
            <EmptyState
              icon={<CalendarDays className="h-5 w-5" />}
              title="Nenhuma tarefa para este dia"
              description="Aproveite para adiantar entregas ou agendar uma nova tarefa."
            />
          ) : (
            <div className="space-y-2.5">
              {(eventsByDay.get(toDateKey(anchor)) ?? []).map((t) => (
                <TaskCard key={t.id} task={t} onSelect={setSelectedTask} />
              ))}
            </div>
          )}
        </Card>
      ) : (
        <div className="space-y-2.5">
          {(eventsQuery.data ?? []).length === 0 ? (
            <Card className="p-6">
              <EmptyState
                icon={<CalendarDays className="h-5 w-5" />}
                title="Agenda vazia"
                description="Nenhuma tarefa com prazo no período selecionado."
              />
            </Card>
          ) : (
            (eventsQuery.data ?? []).map((t) => (
              <TaskCard key={t.id} task={t} onSelect={setSelectedTask} />
            ))
          )}
        </div>
      )}

      {/* Operational Digest */}
      <Card className="p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-[var(--text-primary)]">
              Resumo Operacional
            </h3>
            <p className="text-xs text-[var(--text-secondary)]">
              Visão consolidada de prazos críticos e projetos em atenção ({digestQuery.data?.timezone ?? "America/Sao_Paulo"}).
            </p>
          </div>
          <div className="inline-flex rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface-muted)] p-0.5">
            <button
              type="button"
              onClick={() => setDigestPeriod("daily")}
              className={`rounded-[var(--radius-xs)] px-2.5 py-1 text-xs font-medium cursor-pointer ${
                digestPeriod === "daily" ? "bg-[var(--bg-surface)] text-[var(--text-primary)]" : "text-[var(--text-secondary)]"
              }`}
            >
              Diário
            </button>
            <button
              type="button"
              onClick={() => setDigestPeriod("weekly")}
              className={`rounded-[var(--radius-xs)] px-2.5 py-1 text-xs font-medium cursor-pointer ${
                digestPeriod === "weekly" ? "bg-[var(--bg-surface)] text-[var(--text-primary)]" : "text-[var(--text-secondary)]"
              }`}
            >
              Semanal
            </button>
          </div>
        </div>

        {digestQuery.data && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-[var(--radius-md)] border border-[var(--state-overdue-border)] bg-[var(--state-overdue-bg)] p-3">
              <p className="text-xs font-medium text-[var(--state-overdue-fg)]">Atrasadas</p>
              <p className="mt-1 font-mono text-xl font-bold text-[var(--state-overdue-fg)]">
                {digestQuery.data.overdue.length}
              </p>
            </div>
            <div className="rounded-[var(--radius-md)] border border-[var(--state-today-border)] bg-[var(--state-today-bg)] p-3">
              <p className="text-xs font-medium text-[var(--state-today-fg)]">Vencem hoje</p>
              <p className="mt-1 font-mono text-xl font-bold text-[var(--state-today-fg)]">
                {digestQuery.data.due_today.length}
              </p>
            </div>
            <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-3">
              <p className="text-xs font-medium text-[var(--text-secondary)]">Próximas</p>
              <p className="mt-1 font-mono text-xl font-bold text-[var(--text-primary)]">
                {digestQuery.data.upcoming.length}
              </p>
            </div>
            <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-3">
              <p className="text-xs font-medium text-[var(--text-secondary)]">Projetos em risco</p>
              <p className="mt-1 font-mono text-xl font-bold text-[var(--text-primary)]">
                {digestQuery.data.projects_at_risk.length}
              </p>
            </div>
          </div>
        )}

        {digestQuery.data && digestQuery.data.critical_risk.length > 0 && (
          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              Top Tarefas Críticas
            </p>
            <div className="space-y-1.5">
              {digestQuery.data.critical_risk.slice(0, 3).map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setSelectedTask(t)}
                  className="flex w-full items-center justify-between gap-2 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] px-3 py-2 text-left text-xs hover:bg-[var(--bg-surface-hover)] cursor-pointer"
                >
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-[var(--text-primary)]">{t.title}</p>
                    {t.risk_reasons.length > 0 && (
                      <p className="truncate text-[11px] text-[var(--text-secondary)]">
                        {t.risk_reasons[0]}
                      </p>
                    )}
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    {t.deadline_state !== "NO_DUE_DATE" && (
                      <DeadlineBadge state={t.deadline_state as DeadlineState} />
                    )}
                    <span className="font-mono font-bold text-[var(--state-overdue-fg)]">
                      {t.risk_score}%
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}
      </Card>

      <TaskDetailDrawer task={selectedTask} onClose={() => setSelectedTask(null)} />
    </div>
  );
}

