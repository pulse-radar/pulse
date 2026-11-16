import { useState, type ReactNode } from "react";
import {
  AlertOctagon,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  Clock,
  FileUp,
  Flame,
  FolderKanban,
  ListChecks,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  type LucideIcon,
  MonitorPlay,
} from "lucide-react";
import { motion, type Variants } from "motion/react";
import { useNavigate, useOutletContext } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { useDashboardSummary, type ActivityItem } from "@/features/dashboard/api";
import { TaskCard } from "@/features/tasks/TaskCard";
import { TaskDetailDrawer } from "@/features/tasks/TaskDetailDrawer";
import type { TaskItem, TaskStatus } from "@/features/tasks/types";
import { cn } from "@/shared/lib/cn";
import { Button, Card, CountUp, EmptyState, Skeleton } from "@/shared/ui";

const STATUS_META: Record<TaskStatus, { label: string; color: string }> = {
  TODO: { label: "A fazer", color: "var(--text-muted)" },
  IN_PROGRESS: { label: "Em andamento", color: "var(--accent-primary)" },
  IN_REVIEW: { label: "Em revisão", color: "var(--state-tomorrow-fg)" },
  BLOCKED: { label: "Bloqueada", color: "var(--state-overdue-fg)" },
  DONE: { label: "Concluída", color: "var(--state-completed-fg)" },
  CANCELLED: { label: "Cancelada", color: "var(--border-strong)" },
};

const ACTIVITY_LABELS: Record<string, string> = {
  TASK_CREATED: "criou a tarefa",
  TASK_UPDATED: "atualizou a tarefa",
  TASK_DELETED: "removeu uma tarefa",
  TASK_IMPORTED: "importou a tarefa",
  TASK_COMPLETED: "concluiu a tarefa",
  PROJECT_CREATED: "criou o projeto",
  PROJECT_UPDATED: "atualizou o projeto",
  CHECKLIST_ITEM_ADDED: "adicionou um item de checklist",
  CHECKLIST_ITEM_UPDATED: "atualizou um item de checklist",
  CHECKLIST_ITEM_REMOVED: "removeu um item de checklist",
  DEPENDENCY_ADDED: "vinculou uma dependência",
  DEPENDENCY_REMOVED: "removeu uma dependência",
  COMMENT_ADDED: "comentou em uma tarefa",
  IMPORT_CREATED: "iniciou uma importação",
  IMPORT_ANALYZED: "analisou uma importação",
  IMPORT_CONFIRMED: "concluiu uma importação",
  IMPORT_CANCELLED: "cancelou uma importação",
};

export function activityLabel(act: Pick<ActivityItem, "action">): string {
  return ACTIVITY_LABELS[act.action] ?? act.action.toLowerCase().replace(/_/g, " ");
}

export function greeting(date = new Date()): string {
  const h = date.getHours();
  if (h < 5) return "Boa madrugada";
  if (h < 12) return "Bom dia";
  if (h < 18) return "Boa tarde";
  return "Boa noite";
}

const container: Variants = { hidden: {}, show: { transition: { staggerChildren: 0.07 } } };
const rise: Variants = {
  hidden: { opacity: 0, y: 14 },
  show: { opacity: 1, y: 0, transition: { duration: 0.45, ease: [0.22, 1, 0.36, 1] } },
};

function ProgressRing({ value, total }: { value: number; total: number }) {
  const pct = total > 0 ? value / total : 0;
  const r = 34;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative h-24 w-24 shrink-0" role="img" aria-label={`${Math.round(pct * 100)}% das tarefas concluídas`}>
      <svg viewBox="0 0 84 84" className="h-full w-full -rotate-90" aria-hidden="true">
        <defs>
          <linearGradient id="pulse-ring-grad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#6366f1" />
            <stop offset="60%" stopColor="#7c3aed" />
            <stop offset="100%" stopColor="#06b6d4" />
          </linearGradient>
        </defs>
        <circle cx="42" cy="42" r={r} fill="none" stroke="var(--bg-surface-muted)" strokeWidth="8" />
        <motion.circle
          cx="42"
          cy="42"
          r={r}
          fill="none"
          stroke="url(#pulse-ring-grad)"
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - pct) }}
          transition={{ duration: 1.2, ease: [0.22, 1, 0.36, 1], delay: 0.2 }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-[var(--font-display)] text-xl font-extrabold">
          <CountUp value={Math.round(pct * 100)} />%
        </span>
        <span className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">concluído</span>
      </div>
    </div>
  );
}

interface KpiProps {
  label: string;
  value: number;
  icon: LucideIcon;
  color: string;
  bg: string;
  alert?: "today" | "overdue";
  hint: string;
}

function KpiCard({ label, value, icon: Icon, color, bg, alert, hint }: KpiProps) {
  const active = alert && value > 0;
  return (
    <motion.div variants={rise}>
      <Card
        interactive
        className={cn(
          "group overflow-hidden p-4",
          active && alert === "overdue" && "border-[var(--state-overdue-border)] pulse-animate-overdue",
          active && alert === "today" && "border-[var(--state-today-border)] pulse-animate-today",
        )}
      >
        <div aria-hidden="true" className="absolute inset-x-0 top-0 h-px opacity-70" style={{ background: `linear-gradient(90deg, transparent, ${color}, transparent)` }} />
        <div aria-hidden="true" className="absolute -right-8 -top-8 h-24 w-24 rounded-full opacity-60 blur-2xl transition-opacity group-hover:opacity-100" style={{ background: bg }} />
        <div className="relative flex items-center justify-between gap-2">
          <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--text-secondary)]">{label}</span>
          <span className="flex h-8 w-8 items-center justify-center rounded-[var(--radius-sm)]" style={{ background: bg, color }}>
            <Icon className="h-4 w-4" aria-hidden="true" />
          </span>
        </div>
        <p className="relative mt-3 font-[var(--font-display)] text-3xl font-extrabold tracking-tight" style={{ color: value > 0 ? color : "var(--text-primary)" }}>
          <CountUp value={value} />
        </p>
        <p className="relative mt-1 text-[11px] text-[var(--text-muted)]">{hint}</p>
      </Card>
    </motion.div>
  );
}

function Section({
  title,
  icon: Icon,
  color,
  count,
  action,
  children,
}: {
  title: string;
  icon: LucideIcon;
  color: string;
  count?: number;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <motion.div variants={rise} className="min-w-0">
      <Card elevated className="h-full">
        <div className="flex items-center justify-between gap-2">
          <h2 className="flex items-center gap-2.5 text-base font-bold tracking-normal">
            <span className="flex h-8 w-8 items-center justify-center rounded-[var(--radius-sm)]" style={{ background: `color-mix(in srgb, ${color} 14%, transparent)`, color }}>
              <Icon className="h-4 w-4" aria-hidden="true" />
            </span>
            <span>{title}</span>
            {count !== undefined && (
              <span className="rounded-full bg-[var(--bg-surface-muted)] px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--text-secondary)]">{count}</span>
            )}
          </h2>
          {action}
        </div>
        <div className="mt-4">{children}</div>
      </Card>
    </motion.div>
  );
}

function EmptyLine({ icon: Icon, text }: { icon: LucideIcon; text: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-[var(--radius-md)] border border-dashed border-[var(--border-subtle)] px-4 py-7 text-center">
      <Icon className="h-5 w-5 text-[var(--state-completed-fg)]" aria-hidden="true" />
      <p className="text-sm text-[var(--text-secondary)]">{text}</p>
    </div>
  );
}

function TaskList({ tasks, onSelect, empty }: { tasks: TaskItem[]; onSelect: (t: TaskItem) => void; empty: string }) {
  if (tasks.length === 0) return <EmptyLine icon={CheckCircle2} text={empty} />;
  return (
    <div className="space-y-2.5">
      {tasks.map((task) => (
        <TaskCard key={task.id} task={task} onSelect={onSelect} />
      ))}
    </div>
  );
}

export function DashboardPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { openCreateTask } = useOutletContext<{ openCreateTask: () => void }>();
  const summary = useDashboardSummary();
  const [selectedTask, setSelectedTask] = useState<TaskItem | null>(null);

  if (summary.isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-40 w-full rounded-[var(--radius-xl)]" />
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-28 w-full rounded-[var(--radius-lg)]" />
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

  const { counts, overdue_tasks, today_tasks, upcoming_tasks, priority_tasks, status_distribution, projects_summary, recent_activities } =
    summary.data;

  const firstName = user?.full_name?.split(" ")[0] ?? "";
  const attention = counts.overdue + counts.today;
  const headline =
    counts.overdue > 0
      ? `${counts.overdue} ${counts.overdue === 1 ? "tarefa atrasada pede" : "tarefas atrasadas pedem"} sua atenção.`
      : counts.today > 0
        ? `${counts.today} ${counts.today === 1 ? "tarefa vence" : "tarefas vencem"} hoje.`
        : counts.total_open > 0
          ? "Tudo sob controle por aqui. Nenhum prazo estourando."
          : "Seu radar está limpo. Que tal planejar a próxima entrega?";
  const totalTracked = counts.total_open + counts.completed_total;
  const statusTotal = status_distribution.reduce((n, s) => n + s.count, 0);
  const isEmptyWorkspace = counts.total_open === 0 && counts.completed_total === 0;
  const today = new Intl.DateTimeFormat("pt-BR", { weekday: "long", day: "numeric", month: "long" }).format(new Date());

  const kpis: KpiProps[] = [
    { label: "Atrasadas", value: counts.overdue, icon: AlertOctagon, color: "var(--state-overdue-fg)", bg: "var(--state-overdue-bg)", alert: "overdue", hint: "Prazo já passou" },
    { label: "Para hoje", value: counts.today, icon: Flame, color: "var(--state-today-fg)", bg: "var(--state-today-bg)", alert: "today", hint: "Vencem até 23:59" },
    { label: "Amanhã", value: counts.tomorrow, icon: Clock, color: "var(--state-tomorrow-fg)", bg: "var(--state-tomorrow-bg)", hint: "Prepare-se hoje" },
    { label: "Próx. 7 dias", value: counts.next_7_days, icon: CalendarClock, color: "var(--state-upcoming-fg)", bg: "var(--state-upcoming-bg)", hint: "Semana à frente" },
    { label: "Em risco", value: counts.at_risk, icon: ShieldAlert, color: "var(--accent-primary)", bg: "var(--accent-primary-subtle)", hint: "Motor de risco" },
  ];

  return (
    <motion.div variants={container} initial="hidden" animate="show" className="space-y-6">
      {/* Hero */}
      <motion.section variants={rise} aria-label="Resumo do dia">
        <Card className="overflow-hidden p-0">
          <div aria-hidden="true" className="absolute inset-0 bg-[radial-gradient(40rem_16rem_at_0%_0%,var(--accent-primary-subtle),transparent_70%)]" />
          <div aria-hidden="true" className="absolute -right-16 -top-20 h-64 w-64 rounded-full border border-[var(--border-subtle)]" />
          <motion.div
            aria-hidden="true"
            className="absolute -right-10 -top-14 h-52 w-52 rounded-full border-2 border-dashed border-[var(--card-border-glow)]"
            animate={{ rotate: 360 }}
            transition={{ duration: 80, repeat: Infinity, ease: "linear" }}
          />
          <div className="relative flex flex-col gap-6 p-5 sm:flex-row sm:items-center sm:justify-between sm:p-7">
            <div className="min-w-0">
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-[var(--text-muted)]">{today}</p>
              <h2 className="mt-2 font-[var(--font-display)] text-2xl font-extrabold tracking-tight sm:text-3xl">
                {greeting()}
                {firstName && (
                  <>
                    , <span className="pulse-gradient-text">{firstName}</span>
                  </>
                )}
              </h2>
              <p className={cn("mt-2 max-w-xl text-sm sm:text-base", attention > 0 ? "text-[var(--text-primary)]" : "text-[var(--text-secondary)]")}>
                {attention > 0 && <span className="mr-2 inline-block h-2 w-2 animate-pulse rounded-full bg-[var(--state-today-fg)] align-middle motion-reduce:animate-none" aria-hidden="true" />}
                {headline}
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                <Button type="button" onClick={openCreateTask}>
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  Nova tarefa
                </Button>
                <Button type="button" variant="secondary" onClick={() => navigate("/import")}>
                  <FileUp className="h-4 w-4" aria-hidden="true" />
                  Importar
                </Button>
                <Button type="button" variant="secondary" onClick={() => navigate("/tv")}>
                  <MonitorPlay className="h-4 w-4" aria-hidden="true" />
                  Modo TV
                </Button>
                {counts.overdue > 0 && (
                  <Button type="button" variant="ghost" onClick={() => navigate("/tasks")}>
                    Ver atrasadas <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Button>
                )}
              </div>
            </div>
            {totalTracked > 0 && (
              <div className="flex items-center gap-4 rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)]/50 p-4">
                <ProgressRing value={counts.completed_total} total={totalTracked} />
                <dl className="grid grid-cols-2 gap-x-5 gap-y-2 text-sm">
                  <div>
                    <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Concluídas</dt>
                    <dd className="font-mono font-semibold text-[var(--state-completed-fg)]">
                      <CountUp value={counts.completed_total} />
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Hoje</dt>
                    <dd className="font-mono font-semibold text-[var(--state-completed-fg)]">
                      +<CountUp value={counts.completed_today ?? 0} />
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Em aberto</dt>
                    <dd className="font-mono font-semibold">
                      <CountUp value={counts.total_open} />
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">Em andamento</dt>
                    <dd className="font-mono font-semibold text-[var(--accent-primary)]">
                      <CountUp value={counts.in_progress ?? 0} />
                    </dd>
                  </div>
                  {(counts.blocked ?? 0) > 0 && (
                    <div className="col-span-2">
                      <dt className="sr-only">Bloqueadas</dt>
                      <dd className="text-xs font-medium text-[var(--state-overdue-fg)]">
                        {counts.blocked} {counts.blocked === 1 ? "bloqueada" : "bloqueadas"}
                      </dd>
                    </div>
                  )}
                </dl>
              </div>
            )}
          </div>
        </Card>
      </motion.section>

      {/* KPI Strip */}
      <motion.section variants={container} aria-label="Indicadores operacionais" className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {kpis.map((kpi) => (
          <KpiCard key={kpi.label} {...kpi} />
        ))}
      </motion.section>

      {isEmptyWorkspace ? (
        <motion.div variants={rise}>
          <EmptyState
            icon={<Sparkles className="h-5 w-5" aria-hidden="true" />}
            title="Seu espaço de trabalho está pronto"
            description="Crie sua primeira tarefa ou importe uma lista para acompanhar prazos, prioridades e risco em tempo real."
            action={
              <div className="flex flex-wrap justify-center gap-2">
                <Button type="button" onClick={openCreateTask}>
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  Criar primeira tarefa
                </Button>
                <Button type="button" variant="secondary" onClick={() => navigate("/import")}>
                  <FileUp className="h-4 w-4" aria-hidden="true" />
                  Importar lista
                </Button>
              </div>
            }
          />
        </motion.div>
      ) : (
        <>
          <section className="grid gap-5 lg:grid-cols-2">
            <Section
              title="Atrasadas"
              icon={AlertOctagon}
              color="var(--state-overdue-fg)"
              count={counts.overdue}
              action={
                <Button variant="ghost" size="sm" onClick={() => navigate("/tasks")}>
                  Ver todas
                </Button>
              }
            >
              <TaskList tasks={overdue_tasks} onSelect={setSelectedTask} empty="Nenhuma tarefa atrasada. Excelente!" />
            </Section>
            <Section
              title="Para hoje"
              icon={Flame}
              color="var(--state-today-fg)"
              count={counts.today}
              action={
                <Button variant="ghost" size="sm" onClick={openCreateTask}>
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  Nova
                </Button>
              }
            >
              <TaskList tasks={today_tasks} onSelect={setSelectedTask} empty="Nada vencendo hoje." />
            </Section>
          </section>

          <section className="grid gap-5 lg:grid-cols-2">
            <Section title="Prioritárias e em risco" icon={ShieldAlert} color="var(--accent-primary)">
              <TaskList tasks={priority_tasks} onSelect={setSelectedTask} empty="Nenhuma tarefa crítica no momento." />
            </Section>
            <Section title="Próximos 7 dias" icon={CalendarClock} color="var(--state-upcoming-fg)">
              <TaskList tasks={upcoming_tasks} onSelect={setSelectedTask} empty="Sem vencimentos previstos para a semana." />
            </Section>
          </section>

          <section className="grid gap-5 lg:grid-cols-3">
            <Section
              title="Projetos"
              icon={FolderKanban}
              color="var(--accent-primary)"
              action={
                <Button variant="ghost" size="sm" onClick={() => navigate("/projects")}>
                  Abrir
                </Button>
              }
            >
              {projects_summary.length === 0 ? (
                <EmptyLine icon={FolderKanban} text="Nenhum projeto criado ainda." />
              ) : (
                <div className="space-y-2">
                  {projects_summary.map((proj) => (
                    <button
                      key={proj.id}
                      type="button"
                      onClick={() => navigate(`/tasks?project_id=${proj.id}`)}
                      className="pulse-hover-lift flex w-full items-center justify-between gap-3 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)]/60 px-3 py-2.5 text-left cursor-pointer"
                    >
                      <span className="flex min-w-0 items-center gap-2.5">
                        <span className="h-2.5 w-2.5 shrink-0 rounded-full shadow-[0_0_10px_currentColor]" style={{ backgroundColor: proj.color, color: proj.color }} />
                        <span className="truncate text-sm font-medium">{proj.name}</span>
                      </span>
                      <span className="shrink-0 font-mono text-xs text-[var(--text-secondary)]">
                        {proj.open_tasks} abertas
                        {proj.overdue_tasks > 0 && <span className="ml-1.5 text-[var(--state-overdue-fg)]">· {proj.overdue_tasks} atr.</span>}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </Section>

            <Section title="Por status" icon={ListChecks} color="var(--state-completed-fg)">
              <ul className="space-y-3">
                {status_distribution.map((item, i) => {
                  const meta = STATUS_META[item.status];
                  const pct = statusTotal > 0 ? (item.count / statusTotal) * 100 : 0;
                  return (
                    <li key={item.status}>
                      <div className="flex items-center justify-between text-sm">
                        <span className="flex items-center gap-2 text-[var(--text-secondary)]">
                          <span className="h-2 w-2 rounded-full" style={{ background: meta.color }} aria-hidden="true" />
                          {meta.label}
                        </span>
                        <span className="font-mono font-semibold">{item.count}</span>
                      </div>
                      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-[var(--bg-surface-muted)]" aria-hidden="true">
                        <motion.div
                          className="h-full rounded-full"
                          style={{ background: meta.color }}
                          initial={{ width: 0 }}
                          animate={{ width: `${pct}%` }}
                          transition={{ duration: 0.9, delay: 0.3 + i * 0.06, ease: [0.22, 1, 0.36, 1] }}
                        />
                      </div>
                    </li>
                  );
                })}
              </ul>
            </Section>

            <Section title="Atividades recentes" icon={Sparkles} color="var(--state-tomorrow-fg)">
              {recent_activities.length === 0 ? (
                <EmptyLine icon={Sparkles} text="Nenhuma atividade registrada ainda." />
              ) : (
                <ol className="relative space-y-4 border-l border-[var(--border-subtle)] pl-5">
                  {recent_activities.map((act) => {
                    const title =
                      typeof act.metadata_json?.title === "string"
                        ? act.metadata_json.title
                        : typeof act.metadata_json?.name === "string"
                          ? act.metadata_json.name
                          : "";
                    return (
                      <li key={act.id} className="relative">
                        <span aria-hidden="true" className="absolute -left-[25px] top-1 h-2.5 w-2.5 rounded-full bg-[image:var(--accent-gradient)] ring-4 ring-[var(--bg-surface)]" />
                        <p className="text-xs leading-relaxed text-[var(--text-primary)]">
                          <span className="font-semibold">{act.actor_name ?? "Sistema"}</span> {activityLabel(act)}{" "}
                          {title && <span className="font-medium text-[var(--accent-primary)]">"{title}"</span>}
                        </p>
                        <p className="mt-0.5 font-mono text-[11px] text-[var(--text-muted)]">
                          {new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" }).format(new Date(act.created_at))}
                        </p>
                      </li>
                    );
                  })}
                </ol>
              )}
            </Section>
          </section>
        </>
      )}

      <TaskDetailDrawer task={selectedTask} onClose={() => setSelectedTask(null)} />
    </motion.div>
  );
}
