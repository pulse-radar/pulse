import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, Copy, Link2Off, RefreshCw } from "lucide-react";
import { useState } from "react";

import { ApiError, apiRequest } from "@/shared/lib/api-client";
import { Button, Card, useToast } from "@/shared/ui";

interface LinkStatus {
  active: boolean;
  created_at: string | null;
  url: string | null;
}

export function googleSubscribeUrl(icsUrl: string): string {
  return `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(icsUrl.replace(/^https?:\/\//, "webcal://"))}`;
}

/** Profile: deadlines inside Google Agenda / Outlook / iPhone through a private, read-only link. */
export function CalendarSyncCard() {
  const qc = useQueryClient();
  const { toast } = useToast();
  const [url, setUrl] = useState<string | null>(null);
  const status = useQuery({ queryKey: ["calendar-link"], queryFn: () => apiRequest<LinkStatus>("/api/v1/calendar/link") });
  const create = useMutation({
    mutationFn: () => apiRequest<LinkStatus>("/api/v1/calendar/link", { method: "POST" }),
    onSuccess: (data) => {
      setUrl(data.url);
      qc.setQueryData(["calendar-link"], { ...data, url: null });
    },
    onError: (err) => toast({ type: "error", title: "Não foi possível gerar", description: err instanceof ApiError ? err.message : "" }),
  });
  const revoke = useMutation({
    mutationFn: () => apiRequest<void>("/api/v1/calendar/link", { method: "DELETE" }),
    onSuccess: () => {
      setUrl(null);
      qc.setQueryData(["calendar-link"], { active: false, created_at: null, url: null });
      toast({ type: "success", title: "Link desativado", description: "A agenda conectada para de receber atualizações." });
    },
  });

  const copy = async () => {
    if (!url) return;
    try {
      await navigator.clipboard.writeText(url);
      toast({ type: "success", title: "Link copiado" });
    } catch {
      toast({ type: "error", title: "Copie manualmente", description: url });
    }
  };

  const active = status.data?.active;

  return (
    <Card>
      <h2 className="flex items-center gap-2 text-base font-bold">
        <CalendarPlus className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
        Minha agenda (Google, Outlook, iPhone)
      </h2>
      <p className="mt-1 text-sm text-[var(--text-secondary)]">
        Seus prazos do PULSE aparecem na agenda do celular e se atualizam sozinhos (a cada poucas horas). O link é pessoal e
        só de leitura.
      </p>

      {url ? (
        <div className="mt-3 space-y-2">
          <label htmlFor="ics-url" className="text-xs font-medium text-[var(--text-secondary)]">
            Seu link (guarde: ele aparece só agora)
          </label>
          <input
            id="ics-url"
            readOnly
            value={url}
            onFocus={(e) => e.target.select()}
            className="w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface-muted)] px-3 py-2 font-mono text-xs text-[var(--text-primary)]"
          />
          <div className="flex flex-wrap gap-2">
            <a
              href={googleSubscribeUrl(url)}
              target="_blank"
              rel="noreferrer"
              className="inline-flex min-h-9 items-center gap-1.5 rounded-[var(--radius-sm)] bg-[var(--accent-primary)] px-3 text-xs font-semibold text-white"
            >
              <CalendarPlus className="h-4 w-4" aria-hidden="true" />
              Adicionar ao Google Agenda
            </a>
            <Button type="button" size="sm" variant="ghost" onClick={copy}>
              <Copy className="h-4 w-4" aria-hidden="true" />
              Copiar link
            </Button>
          </div>
          <p className="text-xs text-[var(--text-muted)]">
            Outlook: Adicionar calendário → Assinar da Web. iPhone: Ajustes → Calendário → Contas → Adicionar → Outra →
            Calendário Assinado.
          </p>
        </div>
      ) : (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {active && (
            <span className="text-xs text-[var(--text-muted)]">
              Link ativo desde {new Date(status.data!.created_at!).toLocaleDateString("pt-BR")}.
            </span>
          )}
          <Button type="button" size="sm" loading={create.isPending} onClick={() => create.mutate()}>
            {active ? <RefreshCw className="h-4 w-4" aria-hidden="true" /> : <CalendarPlus className="h-4 w-4" aria-hidden="true" />}
            {active ? "Gerar novo link" : "Conectar minha agenda"}
          </Button>
        </div>
      )}
      {active && (
        <button
          type="button"
          onClick={() => window.confirm("Desativar o link? A agenda conectada para de atualizar.") && revoke.mutate()}
          className="mt-2 inline-flex min-h-9 items-center gap-1.5 text-xs text-[var(--text-muted)] hover:text-[var(--state-overdue-fg)] cursor-pointer"
        >
          <Link2Off className="h-3.5 w-3.5" aria-hidden="true" />
          Desativar link
        </button>
      )}
    </Card>
  );
}
