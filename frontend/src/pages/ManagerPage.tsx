import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Flame, Gauge, ListChecks, Table2, Timer, UserX } from "lucide-react";
import { useMemo, useState } from "react";
import { Navigate } from "react-router-dom";

import { PendingApprovalsCard } from "@/features/approvals/PendingApprovalsCard";
import { useAuth } from "@/features/auth/AuthProvider";
import { useTeams } from "@/features/teams/api";
import { apiRequest } from "@/shared/lib/api-client";
import { cn } from "@/shared/lib/cn";
import { Card, CountUp, Skeleton, UserAvatar } from "@/shared/ui";

interface PersonWorkload {
  user_id: string | null;
  full_name: string;
  avatar_url: string | null;
  department: string | null;
  open: number;
  overdue: number;
  due_today: number;
  due_7d: number;
  later: number;
  blocked: number;
  done_7d: number;
  done_30d_with_due: number;
  on_time_30d: number;
  punctuality: number | null;
  load: "ok" | "attention" | "overloaded";
}

interface TeamWorkload {
  generated_at: string;
  timezone: string;
  average_open: number;
  totals: PersonWorkload;
  people: PersonWorkload[];
}

const SEGMENTS = [
  { key: "overdue", label: "Atrasadas", color: "var(--load-overdue)" },
  { key: "due_today", label: "Hoje", color: "var(--load-today)" },
  { key: "due_7d", label: "Próximos 7 dias", color: "var(--load-week)" },
  { key: "later", label: "Depois / sem data", color: "var(--load-later)" },
] as const;

const LOAD_META = {
  overloaded: { label: "Sobrecarregado", icon: Flame, cls: "bg-[var(--state-overdue-bg)] text-[var(--state-overdue-fg)]" },
  attention: { label: "Atenção", icon: AlertTriangle, cls: "bg-[var(--state-today-bg)] text-[var(--state-today-fg)]" },
  ok: { label: "Equilibrado", icon: CheckCircle2, cls: "bg-[var(--state-completed-bg)] text-[var(--state-completed-fg)]" },
} as const;

type SortKey = "overdue" | "open" | "done_7d" | "punctuality";

function WorkloadBar({ person, max }: { person: PersonWorkload; max: number }) {
  const total = person.open;
  return (
    <div className="flex h-3 w-full items-center" role="img" aria-label={SEGMENTS.map((s) => `${s.label}: ${person[s.key]}`).join(", ")}>
      <div className="flex h-full gap-[2px]" style={{ width: `${max ? Math.max(4, (total / max) * 100) : 0}%` }}>
        {SEGMENTS.map((s) => {
          const v = person[s.key];
          if (!v) return null;
          return (
            <span
              key={s.key}
              title={`${s.label}: ${v}`}
              className="h-full first:rounded-l-[4px] last:rounded-r-[4px] transition-[filter] hover:brightness-110"
              style={{ flexGrow: v, flexBasis: 0, backgroundColor: s.color }}
            />
          );
        })}
      </div>
      {total === 0 && <span className="text-xs text-[var(--text-muted)]">Sem tarefas abertas</span>}
    </div>
  );
}

function Kpi({ icon: Icon, label, value, suffix, hint }: { icon: typeof Gauge; label: string; value: number | null; suffix?: string; hint?: string }) {
  return (
    <Card className="p-4">
      <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
        <Icon className="h-3.5 w-3.5" aria-hidden="true" />
        {label}
      </p>
      <p className="mt-2 font-mono text-3xl font-bold tabular-nums text-[var(--text-primary)]">
        {value === null ? "—" : <CountUp value={value} />}
        {value !== null && suffix}
      </p>
      {hint && <p className="mt-1 text-xs text-[var(--text-secondary)]">{hint}</p>}
    </Card>
  );
}

/** Manager panel (owners/admins): who is overloaded, who is late, punctuality. */
export function ManagerPage() {
  const { organization } = useAuth();
  const isAdmin = organization?.role === "OWNER" || organization?.role === "ADMIN";
  const teams = useTeams();
  const [teamId, setTeamId] = useState("");
  const [sort, setSort] = useState<SortKey>("overdue");
  const [asTable, setAsTable] = useState(false);

  const data = useQuery({
    queryKey: ["dashboard", "team", teamId],
    queryFn: () => apiRequest<TeamWorkload>(`/api/v1/dashboard/team${teamId ? `?team_id=${teamId}` : ""}`),
    enabled: isAdmin,
    refetchInterval: 120_000,
  });

  const people = useMemo(() => {
    const rows = [...(data.data?.people ?? [])];
    const val = (p: PersonWorkload) => (sort === "punctuality" ? (p.punctuality ?? 101) : p[sort]);
    rows.sort((a, b) => {
      if (a.user_id === null) return 1;
      if (b.user_id === null) return -1;
      return sort === "punctuality" ? val(a) - val(b) : val(b) - val(a) || a.full_name.localeCompare(b.full_name);
    });
    return rows;
  }, [data.data, sort]);

  if (organization && !isAdmin) return <Navigate to="/dashboard" replace />;

  const totals = data.data?.totals;
  const max = Math.max(1, ...people.map((p) => p.open));
  const overloaded = people.filter((p) => p.user_id && p.load === "overloaded").length;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filtros">
          <label htmlFor="mgr-team" className="sr-only">
            Time
          </label>
          <select
            id="mgr-team"
            value={teamId}
            onChange={(e) => setTeamId(e.target.value)}
            className="h-10 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
          >
            <option value="">Todos os times</option>
            {(teams.data ?? []).map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
          <label htmlFor="mgr-sort" className="sr-only">
            Ordenar por
          </label>
          <select
            id="mgr-sort"
            value={sort}
            onChange={(e) => setSort(e.target.value as SortKey)}
            className="h-10 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
          >
            <option value="overdue">Mais atrasos</option>
            <option value="open">Mais tarefas abertas</option>
            <option value="done_7d">Mais entregas na semana</option>
            <option value="punctuality">Menor pontualidade</option>
          </select>
        </div>
        <button
          type="button"
          onClick={() => setAsTable((v) => !v)}
          aria-pressed={asTable}
          className="inline-flex h-10 items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
        >
          <Table2 className="h-4 w-4" aria-hidden="true" />
          {asTable ? "Ver barras" : "Ver tabela"}
        </button>
      </div>

      {data.isLoading ? (
        <Skeleton className="h-64" />
      ) : data.isError || !totals ? (
        <Card className="p-6 text-sm text-[var(--text-secondary)]">Não foi possível carregar o painel.</Card>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi icon={ListChecks} label="Abertas" value={totals.open} hint={`Média de ${data.data?.average_open ?? 0} por pessoa`} />
            <Kpi icon={Timer} label="Atrasadas" value={totals.overdue} hint={overloaded === 0 ? "Ninguém sobrecarregado" : overloaded === 1 ? "1 pessoa sobrecarregada" : `${overloaded} pessoas sobrecarregadas`} />
            <Kpi icon={CheckCircle2} label="Concluídas (7 dias)" value={totals.done_7d} />
            <Kpi icon={Gauge} label="Pontualidade (30 dias)" value={totals.punctuality} suffix="%" hint="Entregues até o prazo" />
          </div>

          <PendingApprovalsCard />

          <Card className="p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-bold">Carga por pessoa</h2>
              <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[var(--text-secondary)]" aria-label="Legenda">
                {SEGMENTS.map((s) => (
                  <li key={s.key} className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-[3px]" style={{ backgroundColor: s.color }} aria-hidden="true" />
                    {s.label}
                  </li>
                ))}
              </ul>
            </div>

            {people.length === 0 ? (
              <p className="mt-6 text-sm text-[var(--text-muted)]">Nenhuma pessoa neste filtro.</p>
            ) : asTable ? (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full min-w-[640px] text-left text-sm">
                  <thead className="text-xs uppercase tracking-wider text-[var(--text-muted)]">
                    <tr>
                      <th className="py-2 pr-3 font-semibold">Pessoa</th>
                      {SEGMENTS.map((s) => (
                        <th key={s.key} className="px-2 py-2 text-right font-semibold">
                          {s.label}
                        </th>
                      ))}
                      <th className="px-2 py-2 text-right font-semibold">Concluídas 7d</th>
                      <th className="px-2 py-2 text-right font-semibold">Pontualidade</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {people.map((p) => (
                      <tr key={p.user_id ?? "none"}>
                        <td className="py-2 pr-3 font-medium">{p.full_name}</td>
                        {SEGMENTS.map((s) => (
                          <td key={s.key} className="px-2 py-2 text-right font-mono tabular-nums">
                            {p[s.key]}
                          </td>
                        ))}
                        <td className="px-2 py-2 text-right font-mono tabular-nums">{p.done_7d}</td>
                        <td className="px-2 py-2 text-right font-mono tabular-nums">{p.punctuality === null ? "—" : `${p.punctuality}%`}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <ul className="mt-4 divide-y divide-[var(--border-subtle)]">
                {people.map((p) => {
                  const meta = LOAD_META[p.load];
                  const LoadIcon = meta.icon;
                  return (
                    <li key={p.user_id ?? "none"} className="grid gap-3 py-3 sm:grid-cols-[minmax(0,240px)_minmax(0,1fr)_auto] sm:items-center">
                      <div className="flex min-w-0 items-center gap-3">
                        {p.user_id ? (
                          <UserAvatar name={p.full_name} url={p.avatar_url} size={40} />
                        ) : (
                          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[var(--bg-surface-muted)] text-[var(--text-muted)]">
                            <UserX className="h-5 w-5" aria-hidden="true" />
                          </span>
                        )}
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-[var(--text-primary)]">{p.full_name}</p>
                          <p className="truncate text-xs text-[var(--text-secondary)]">{p.department || (p.user_id ? "Sem setor" : "Tarefas sem dono")}</p>
                        </div>
                      </div>
                      <div className="min-w-0">
                        <WorkloadBar person={p} max={max} />
                        <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
                          <strong className="font-mono text-[var(--text-primary)]">{p.open}</strong> {p.open === 1 ? "aberta" : "abertas"}
                          {p.overdue > 0 && (
                            <>
                              {" · "}
                              <strong className="font-mono text-[var(--text-primary)]">{p.overdue}</strong> {p.overdue === 1 ? "atrasada" : "atrasadas"}
                            </>
                          )}
                          {p.due_today > 0 && <> · {p.due_today} hoje</>}
                          {p.blocked > 0 && <> · {p.blocked} {p.blocked === 1 ? "bloqueada" : "bloqueadas"}</>}
                        </p>
                      </div>
                      <div className="flex items-center gap-3 sm:justify-end">
                        <div className="text-right text-xs text-[var(--text-secondary)]">
                          <p>
                            <strong className="font-mono text-[var(--text-primary)]">{p.done_7d}</strong> entregues/semana
                          </p>
                          <p>Pontualidade {p.punctuality === null ? "—" : <strong className="font-mono text-[var(--text-primary)]">{p.punctuality}%</strong>}</p>
                        </div>
                        {p.user_id && (
                          <span className={cn("inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-1 text-[11px] font-semibold", meta.cls)}>
                            <LoadIcon className="h-3.5 w-3.5" aria-hidden="true" />
                            {meta.label}
                          </span>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>
          <p className="text-xs text-[var(--text-muted)]">
            Sobrecarregado: 3+ atrasadas ou bem acima da média de tarefas abertas. Atenção: alguma atrasada ou acima da média.
            Pontualidade: tarefas concluídas nos últimos 30 dias que foram entregues até o prazo.
          </p>
        </>
      )}
    </div>
  );
}
