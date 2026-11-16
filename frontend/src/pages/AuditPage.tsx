import { useQuery } from "@tanstack/react-query";
import { Download, ScrollText } from "lucide-react";
import { useState } from "react";
import { Navigate } from "react-router-dom";

import { actionLabel } from "@/features/audit/labels";
import { useAuth } from "@/features/auth/AuthProvider";
import { useOrganizationMembers } from "@/features/tasks/api";
import { env } from "@/shared/config/env";
import { apiRequest } from "@/shared/lib/api-client";
import { cn } from "@/shared/lib/cn";
import { Button, Card, Skeleton } from "@/shared/ui";

export interface AuditEntry {
  id: string;
  created_at: string;
  action: string;
  entity_type: string;
  entity_id: string;
  entity_label: string | null;
  actor_id: string | null;
  actor_name: string | null;
}

const CATEGORIES: [string, string][] = [
  ["", "Tudo"],
  ["tasks", "Tarefas"],
  ["projects", "Projetos"],
  ["people", "Pessoas e times"],
  ["files", "Anexos"],
  ["templates", "Modelos"],
  ["imports", "Importações"],
  ["security", "Acesso e segurança"],
];
const PAGE = 50;
const field =
  "min-h-10 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]";

function dayKey(iso: string) {
  return new Date(iso).toLocaleDateString("pt-BR", { weekday: "long", day: "2-digit", month: "long" });
}

/** Owners/admins: everything that happened in the workspace, filterable and exportable. */
export function AuditPage() {
  const { organization } = useAuth();
  const members = useOrganizationMembers();
  const [category, setCategory] = useState("");
  const [actor, setActor] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const [page, setPage] = useState(0);

  const params = new URLSearchParams();
  if (category) params.set("category", category);
  if (actor) params.set("actor_id", actor);
  if (since) params.set("since", since);
  if (until) params.set("until", until);
  const filters = params.toString();
  const list = useQuery({
    queryKey: ["audit", filters, page],
    queryFn: () =>
      apiRequest<{ items: AuditEntry[]; total: number }>(`/api/v1/audit?${filters}${filters ? "&" : ""}limit=${PAGE}&offset=${page * PAGE}`),
    enabled: organization?.role === "OWNER" || organization?.role === "ADMIN",
  });

  if (organization && organization.role !== "OWNER" && organization.role !== "ADMIN") {
    return <Navigate to="/dashboard" replace />;
  }

  const set = (fn: (v: string) => void) => (v: string) => {
    fn(v);
    setPage(0);
  };
  const items = list.data?.items ?? [];
  const total = list.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE));
  let lastDay = "";

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <Card>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="flex flex-col gap-1 text-xs font-medium text-[var(--text-secondary)]">
            Tipo
            <select className={field} value={category} onChange={(e) => set(setCategory)(e.target.value)}>
              {CATEGORIES.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-[var(--text-secondary)]">
            Pessoa
            <select className={field} value={actor} onChange={(e) => set(setActor)(e.target.value)}>
              <option value="">Todas</option>
              {members.data?.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.full_name}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-[var(--text-secondary)]">
            De
            <input type="date" className={field} value={since} onChange={(e) => set(setSince)(e.target.value)} />
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-[var(--text-secondary)]">
            Até
            <input type="date" className={field} value={until} onChange={(e) => set(setUntil)(e.target.value)} />
          </label>
        </div>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs text-[var(--text-muted)]">{list.isSuccess && `${total} registro${total === 1 ? "" : "s"}`}</p>
          <a
            href={`${env.apiUrl}/api/v1/audit/export.csv${filters ? `?${filters}` : ""}`}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-default)] px-3 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
          >
            <Download className="h-4 w-4" aria-hidden="true" />
            Baixar planilha (CSV)
          </a>
        </div>
      </Card>

      <Card>
        {list.isLoading && <Skeleton className="h-64" />}
        {list.isError && <p className="text-sm text-[var(--state-overdue-fg)]">Não foi possível carregar o histórico.</p>}
        {list.isSuccess && items.length === 0 && (
          <div className="py-10 text-center text-sm text-[var(--text-muted)]">
            <ScrollText className="mx-auto mb-2 h-6 w-6 opacity-60" aria-hidden="true" />
            Nada registrado com esses filtros.
          </div>
        )}
        <ol aria-label="Histórico de auditoria" className="space-y-1">
          {items.map((e) => {
            const day = dayKey(e.created_at);
            const header = day !== lastDay;
            lastDay = day;
            return (
              <li key={e.id}>
                {header && (
                  <p className="pb-1 pt-3 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)] first:pt-0">{day}</p>
                )}
                <div className="flex items-start gap-3 rounded-[var(--radius-sm)] px-2 py-2 hover:bg-[var(--bg-surface-hover)]">
                  <span className="w-12 shrink-0 pt-0.5 font-mono text-xs text-[var(--text-muted)]">
                    {new Date(e.created_at).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}
                  </span>
                  <p className="min-w-0 text-sm text-[var(--text-secondary)]">
                    <span className="font-semibold text-[var(--text-primary)]">{e.actor_name ?? "Sistema"}</span> {actionLabel(e.action)}
                    {e.entity_label && (
                      <>
                        {" "}
                        <span className="break-words font-medium text-[var(--text-primary)]">“{e.entity_label}”</span>
                      </>
                    )}
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
        {pages > 1 && (
          <div className="mt-4 flex items-center justify-between gap-2">
            <Button type="button" variant="ghost" size="sm" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
              Mais recentes
            </Button>
            <span className={cn("text-xs text-[var(--text-muted)]")}>
              Página {page + 1} de {pages}
            </span>
            <Button type="button" variant="ghost" size="sm" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>
              Mais antigos
            </Button>
          </div>
        )}
      </Card>
    </div>
  );
}
