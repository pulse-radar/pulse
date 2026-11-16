import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, FileBarChart, Mail, MessageCircle, Send, X } from "lucide-react";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { ApiError, apiRequest } from "@/shared/lib/api-client";
import { Button, Card, Skeleton, useToast } from "@/shared/ui";

interface ReportSettings {
  enabled: boolean;
  weekday: number;
  hour: number;
  send_email: boolean;
  send_whatsapp: boolean;
  last_sent_on: string | null;
  recipients: string[];
}

const WEEKDAYS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"];
const KEY = ["weekly-report", "settings"] as const;
const selectClass =
  "h-10 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]";

/** Configurações: weekly report for owners/admins (day, hour, channels, preview, send now). */
export function WeeklyReportCard() {
  const { toast } = useToast();
  const qc = useQueryClient();
  const settings = useQuery({ queryKey: KEY, queryFn: () => apiRequest<ReportSettings>("/api/v1/weekly-report/settings") });
  const [preview, setPreview] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: (patch: Partial<ReportSettings>) =>
      apiRequest<ReportSettings>("/api/v1/weekly-report/settings", { method: "PUT", body: JSON.stringify(patch) }),
    onSuccess: (data) => qc.setQueryData(KEY, data),
    onError: (err) => toast({ type: "error", title: "Não foi possível salvar", description: err instanceof ApiError ? err.message : "" }),
  });
  const sendNow = useMutation({
    mutationFn: () => apiRequest<{ emails: number; whatsapp: number }>("/api/v1/weekly-report/send-now", { method: "POST" }),
    onSuccess: (r) =>
      toast({
        type: r.emails || r.whatsapp ? "success" : "info",
        title: r.emails || r.whatsapp ? "Relatório enviado" : "Nada foi enviado",
        description: r.emails || r.whatsapp ? `${r.emails} e-mail(s) · ${r.whatsapp} WhatsApp` : "Confira os canais e se o e-mail/WhatsApp estão configurados.",
      }),
    onError: (err) => toast({ type: "error", title: "Falha no envio", description: err instanceof ApiError ? err.message : "" }),
  });
  const openPreview = useMutation({
    mutationFn: async () => {
      const res = await fetch("/api/v1/weekly-report/preview", { credentials: "include" });
      if (!res.ok) throw new Error("Não foi possível gerar a prévia.");
      return res.text();
    },
    onSuccess: setPreview,
    onError: (err) => toast({ type: "error", title: "Prévia indisponível", description: err instanceof Error ? err.message : "" }),
  });

  useEffect(() => {
    if (!preview) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setPreview(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [preview]);

  if (settings.isLoading || !settings.data) return <Skeleton className="h-40" />;
  const s = settings.data;

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-base font-bold">
            <FileBarChart className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
            Relatório semanal
          </h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Concluídas, atrasadas, pontualidade, entregas por pessoa e o que vence na próxima semana.
          </p>
        </div>
        <label className="flex cursor-pointer items-center gap-2 text-sm font-medium">
          <input
            type="checkbox"
            checked={s.enabled}
            onChange={(e) => save.mutate({ enabled: e.target.checked })}
            className="h-4 w-4 accent-[var(--accent-primary)]"
          />
          {s.enabled ? "Ativo" : "Desativado"}
        </label>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2 text-sm text-[var(--text-secondary)]">
        Enviar toda
        <label htmlFor="wr-day" className="sr-only">
          Dia da semana
        </label>
        <select id="wr-day" className={selectClass} value={s.weekday} disabled={!s.enabled} onChange={(e) => save.mutate({ weekday: Number(e.target.value) })}>
          {WEEKDAYS.map((d, i) => (
            <option key={d} value={i}>
              {d.toLowerCase()}
            </option>
          ))}
        </select>
        às
        <label htmlFor="wr-hour" className="sr-only">
          Horário
        </label>
        <select id="wr-hour" className={selectClass} value={s.hour} disabled={!s.enabled} onChange={(e) => save.mutate({ hour: Number(e.target.value) })}>
          {Array.from({ length: 24 }, (_, h) => (
            <option key={h} value={h}>
              {String(h).padStart(2, "0")}:00
            </option>
          ))}
        </select>
      </div>

      <div className="mt-3 flex flex-wrap gap-4 text-sm">
        <label className="flex cursor-pointer items-center gap-2">
          <input type="checkbox" checked={s.send_email} disabled={!s.enabled} onChange={(e) => save.mutate({ send_email: e.target.checked })} className="accent-[var(--accent-primary)]" />
          <Mail className="h-4 w-4 text-[var(--text-muted)]" aria-hidden="true" />
          E-mail para donos e administradores
        </label>
        <label className="flex cursor-pointer items-center gap-2">
          <input type="checkbox" checked={s.send_whatsapp} disabled={!s.enabled} onChange={(e) => save.mutate({ send_whatsapp: e.target.checked })} className="accent-[var(--accent-primary)]" />
          <MessageCircle className="h-4 w-4 text-emerald-500" aria-hidden="true" />
          Resumo no WhatsApp (grupo geral, ou no número dos administradores)
        </label>
      </div>

      {s.send_email && s.recipients.length > 0 && (
        <p className="mt-3 text-xs text-[var(--text-muted)]">Recebem por e-mail: {s.recipients.join(", ")}</p>
      )}
      {s.last_sent_on && <p className="mt-1 text-xs text-[var(--text-muted)]">Último envio: {new Date(`${s.last_sent_on}T12:00:00`).toLocaleDateString("pt-BR")}</p>}

      <div className="mt-4 flex flex-wrap gap-2">
        <Button type="button" variant="secondary" size="sm" loading={openPreview.isPending} onClick={() => openPreview.mutate()}>
          <Eye className="h-4 w-4" aria-hidden="true" />
          Ver prévia
        </Button>
        <Button type="button" variant="ghost" size="sm" loading={sendNow.isPending} onClick={() => sendNow.mutate()}>
          <Send className="h-4 w-4" aria-hidden="true" />
          Enviar agora
        </Button>
      </div>

      {preview &&
        createPortal(
        <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/60 p-3 backdrop-blur-sm" onClick={() => setPreview(null)}>
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Prévia do relatório semanal"
            onClick={(e) => e.stopPropagation()}
            className="relative flex h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[#06080f]"
          >
            <button
              type="button"
              onClick={() => setPreview(null)}
              aria-label="Fechar prévia"
              className="absolute right-3 top-3 z-10 rounded-full bg-white/10 p-2 text-white hover:bg-white/20 cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
            <iframe title="Prévia do relatório" srcDoc={preview} sandbox="" className="h-full w-full border-0" />
          </div>
        </div>,
          document.body,
        )}
    </Card>
  );
}
