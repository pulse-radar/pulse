import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bug, Check, ChevronDown, Monitor, Server } from "lucide-react";
import { useState } from "react";

import { apiRequest } from "@/shared/lib/api-client";
import { Button, Card, Skeleton, useToast } from "@/shared/ui";

export interface AppErrorItem {
  id: string;
  source: "frontend" | "backend";
  message: string;
  stack: string | null;
  url: string | null;
  user_agent: string | null;
  release: string | null;
  count: number;
  created_at: string;
  last_seen_at: string;
  resolved_at: string | null;
}

const when = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

/** Settings: errors people hit while using PULSE (browser) and API failures. */
export function ErrorsCard() {
  const qc = useQueryClient();
  const { toast } = useToast();
  const [open, setOpen] = useState<string | null>(null);
  const list = useQuery({ queryKey: ["app-errors"], queryFn: () => apiRequest<AppErrorItem[]>("/api/v1/errors") });
  const resolve = useMutation({
    mutationFn: (id: string) => apiRequest<AppErrorItem>(`/api/v1/errors/${id}/resolve`, { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["app-errors"] });
      toast({ type: "success", title: "Marcado como resolvido", description: "Se acontecer de novo, ele volta para a lista." });
    },
  });
  const items = list.data ?? [];

  return (
    <Card>
      <h2 className="flex items-center gap-2 text-base font-bold">
        <Bug className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
        Erros do app
        {items.length > 0 && (
          <span className="rounded-full bg-[var(--state-overdue-bg)] px-2 py-0.5 text-[11px] font-semibold text-[var(--state-overdue-fg)]">
            {items.length}
          </span>
        )}
      </h2>
      <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
        Falhas que alguém da equipe encontrou ao usar o PULSE. Repetições do mesmo erro são agrupadas.
      </p>
      <div className="mt-3 space-y-2">
        {list.isLoading && <Skeleton className="h-16" />}
        {list.isSuccess && items.length === 0 && (
          <p className="flex items-center gap-2 rounded-[var(--radius-sm)] bg-[var(--state-completed-bg)] px-3 py-2 text-sm text-[var(--state-completed-fg)]">
            <Check className="h-4 w-4" aria-hidden="true" />
            Nenhum erro em aberto.
          </p>
        )}
        <ul aria-label="Erros em aberto" className="space-y-2">
          {items.map((e) => {
            const Icon = e.source === "backend" ? Server : Monitor;
            const expanded = open === e.id;
            return (
              <li key={e.id} className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-3">
                <div className="flex items-start gap-2">
                  <Icon className="mt-0.5 h-4 w-4 shrink-0 text-[var(--text-muted)]" aria-label={e.source === "backend" ? "Servidor" : "Navegador"} />
                  <div className="min-w-0 flex-1">
                    <p className="break-words text-sm font-medium text-[var(--text-primary)]">{e.message}</p>
                    <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                      {e.count}× · última vez {when(e.last_seen_at)}
                      {e.url && ` · ${e.url}`}
                      {e.release && ` · versão ${e.release}`}
                    </p>
                  </div>
                </div>
                <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                  {e.stack ? (
                    <button
                      type="button"
                      aria-expanded={expanded}
                      onClick={() => setOpen(expanded ? null : e.id)}
                      className="inline-flex min-h-9 items-center gap-1 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
                    >
                      <ChevronDown className={`h-3.5 w-3.5 transition-transform ${expanded ? "rotate-180" : ""}`} aria-hidden="true" />
                      Detalhes técnicos
                    </button>
                  ) : (
                    <span />
                  )}
                  <Button type="button" size="sm" variant="ghost" loading={resolve.isPending && resolve.variables === e.id} onClick={() => resolve.mutate(e.id)}>
                    <Check className="h-4 w-4" aria-hidden="true" />
                    Resolvido
                  </Button>
                </div>
                {expanded && e.stack && (
                  <pre className="mt-2 max-h-56 overflow-auto rounded-[var(--radius-sm)] bg-[var(--bg-surface-muted)] p-2 font-mono text-[11px] leading-relaxed text-[var(--text-secondary)]">
                    {e.stack}
                  </pre>
                )}
              </li>
            );
          })}
        </ul>
      </div>
    </Card>
  );
}
