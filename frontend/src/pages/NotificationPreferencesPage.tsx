import { ArrowLeft, Bell, Clock, Globe, MessageCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import {
  useNotificationPreferences,
  useUpdateNotificationPreferences,
  useWorkerStatus,
} from "@/features/notifications/api";
import { ApiError } from "@/shared/lib/api-client";
import { Button, Card, Skeleton, useToast } from "@/shared/ui";

const COMMON_TIMEZONES = [
  "America/Sao_Paulo",
  "America/Manaus",
  "America/Fortaleza",
  "America/New_York",
  "Europe/Lisbon",
  "Europe/London",
  "UTC",
];

const OFFSET_OPTIONS = [
  { days: 7, label: "7 dias antes" },
  { days: 5, label: "5 dias antes" },
  { days: 3, label: "3 dias antes" },
  { days: 1, label: "1 dia antes (amanhã)" },
  { days: 0, label: "No dia do vencimento" },
  { days: -1, label: "Após o vencimento (atraso)" },
];

export function NotificationPreferencesPage() {
  const navigate = useNavigate();
  const { organization } = useAuth();
  const { toast } = useToast();
  const isAdmin = organization?.role === "OWNER" || organization?.role === "ADMIN";

  const prefsQuery = useNotificationPreferences();
  const updatePrefs = useUpdateNotificationPreferences();
  const workerStatus = useWorkerStatus(isAdmin);

  const [timezone, setTimezone] = useState("America/Sao_Paulo");
  const [preferredHour, setPreferredHour] = useState(9);
  const [preferredMinute, setPreferredMinute] = useState(0);
  const [offsets, setOffsets] = useState<number[]>([7, 5, 3, 1, 0, -1]);
  const [notifyAssigned, setNotifyAssigned] = useState(true);
  const [notifyParticipating, setNotifyParticipating] = useState(true);
  const [notifyProjectWatched, setNotifyProjectWatched] = useState(false);
  const [inAppEnabled, setInAppEnabled] = useState(true);
  const [digestDaily, setDigestDaily] = useState(true);
  const [digestWeekly, setDigestWeekly] = useState(true);

  useEffect(() => {
    if (prefsQuery.data) {
      setTimezone(prefsQuery.data.timezone);
      setPreferredHour(prefsQuery.data.preferred_hour);
      setPreferredMinute(prefsQuery.data.preferred_minute);
      setOffsets(prefsQuery.data.offsets_days);
      setNotifyAssigned(prefsQuery.data.notify_assigned);
      setNotifyParticipating(prefsQuery.data.notify_participating);
      setNotifyProjectWatched(prefsQuery.data.notify_project_watched);
      setInAppEnabled(prefsQuery.data.in_app_enabled);
      setDigestDaily(prefsQuery.data.digest_daily_enabled);
      setDigestWeekly(prefsQuery.data.digest_weekly_enabled);
    }
  }, [prefsQuery.data]);

  const toggleOffset = (days: number) => {
    setOffsets((prev) =>
      prev.includes(days) ? prev.filter((d) => d !== days) : [...prev, days],
    );
  };

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    updatePrefs.mutate(
      {
        timezone,
        preferred_hour: preferredHour,
        preferred_minute: preferredMinute,
        offsets_days: offsets,
        notify_assigned: notifyAssigned,
        notify_participating: notifyParticipating,
        notify_project_watched: notifyProjectWatched,
        in_app_enabled: inAppEnabled,
        digest_daily_enabled: digestDaily,
        digest_weekly_enabled: digestWeekly,
      },
      {
        onSuccess: () => {
          toast({ type: "success", title: "Preferências salvas" });
        },
        onError: (err) => {
          toast({
            type: "error",
            title: "Erro ao salvar preferências",
            description: err instanceof ApiError ? err.message : "Tente novamente.",
          });
        },
      },
    );
  };

  if (prefsQuery.isLoading) {
    return <Skeleton className="h-96" />;
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <div className="flex items-center gap-3">
        <Button variant="ghost" size="sm" onClick={() => navigate("/notifications")}>
          <ArrowLeft className="h-4 w-4" />
          Voltar
        </Button>
        <div>
          <h2 className="text-base font-semibold text-[var(--text-primary)]">
            Preferências de Notificações e Lembretes
          </h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Configure fuso horário, horário preferencial de envio e antecedências ativas.
          </p>
        </div>
      </div>

      <form onSubmit={handleSave} className="space-y-5">
        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <Globe className="h-4 w-4 text-[var(--accent-primary)]" />
            Fuso horário e horário preferencial
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-secondary)]">
                Timezone (IANA)
              </label>
              <select
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
                className="h-9 w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--text-primary)]"
              >
                {COMMON_TIMEZONES.map((tz) => (
                  <option key={tz} value={tz}>
                    {tz}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-[var(--text-secondary)]">
                  Hora
                </label>
                <input
                  type="number"
                  min={0}
                  max={23}
                  value={preferredHour}
                  onChange={(e) => setPreferredHour(Number(e.target.value))}
                  className="h-9 w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--text-primary)]"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-[var(--text-secondary)]">
                  Min
                </label>
                <input
                  type="number"
                  min={0}
                  max={59}
                  value={preferredMinute}
                  onChange={(e) => setPreferredMinute(Number(e.target.value))}
                  className="h-9 w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--text-primary)]"
                />
              </div>
            </div>
          </div>
        </Card>

        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <Clock className="h-4 w-4 text-[var(--accent-primary)]" />
            Antecedências de lembrete
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {OFFSET_OPTIONS.map((opt) => (
              <label
                key={opt.days}
                className="flex items-center gap-2.5 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] px-3 py-2 text-sm text-[var(--text-primary)] cursor-pointer hover:bg-[var(--bg-surface-hover)]"
              >
                <input
                  type="checkbox"
                  checked={offsets.includes(opt.days)}
                  onChange={() => toggleOffset(opt.days)}
                  className="accent-[var(--accent-primary)]"
                />
                {opt.label}
              </label>
            ))}
          </div>
        </Card>

        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <Bell className="h-4 w-4 text-[var(--accent-primary)]" />
            Escopo e Resumos
          </div>
          <div className="space-y-2 text-sm text-[var(--text-primary)]">
            <label className="flex items-center gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={notifyAssigned}
                onChange={(e) => setNotifyAssigned(e.target.checked)}
                className="accent-[var(--accent-primary)]"
              />
              Receber lembretes de tarefas atribuídas a mim
            </label>
            <label className="flex items-center gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={notifyParticipating}
                onChange={(e) => setNotifyParticipating(e.target.checked)}
                className="accent-[var(--accent-primary)]"
              />
              Receber lembretes de tarefas em que participo
            </label>
            <label className="flex items-center gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={notifyProjectWatched}
                onChange={(e) => setNotifyProjectWatched(e.target.checked)}
                className="accent-[var(--accent-primary)]"
              />
              Receber alertas de projetos acompanhados
            </label>
            <label className="flex items-center gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={digestDaily}
                onChange={(e) => setDigestDaily(e.target.checked)}
                className="accent-[var(--accent-primary)]"
              />
              Habilitar resumo operacional diário
            </label>
            <label className="flex items-center gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={digestWeekly}
                onChange={(e) => setDigestWeekly(e.target.checked)}
                className="accent-[var(--accent-primary)]"
              />
              Habilitar resumo operacional semanal
            </label>
          </div>
        </Card>

        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <MessageCircle className="h-4 w-4 text-[var(--accent-primary)]" />
            Canais de Entrega
          </div>
          <div className="space-y-2 text-sm">
            <label className="flex items-center justify-between rounded-[var(--radius-sm)] border border-[var(--border-subtle)] px-3 py-2 cursor-pointer">
              <span className="flex items-center gap-2.5">
                <input
                  type="checkbox"
                  checked={inAppEnabled}
                  onChange={(e) => setInAppEnabled(e.target.checked)}
                  className="accent-[var(--accent-primary)]"
                />
                Notificações internas (PULSE)
              </span>
              <span className="rounded bg-[var(--state-completed-bg)] px-2 py-0.5 text-xs font-medium text-[var(--state-completed-fg)]">
                Ativo
              </span>
            </label>

            <div className="flex items-center justify-between rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)]/60 px-3 py-2 text-[var(--text-muted)]">
              <span>WhatsApp (Evolution API)</span>
              <span className="text-xs">Preparado · Integração na próxima etapa</span>
            </div>

            <div className="flex items-center justify-between rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)]/60 px-3 py-2 text-[var(--text-muted)]">
              <span>E-mail</span>
              <span className="text-xs">Em preparação</span>
            </div>
          </div>
        </Card>

        <div className="flex justify-end">
          <Button type="submit" loading={updatePrefs.isPending}>
            Salvar preferências
          </Button>
        </div>
      </form>

      {isAdmin && workerStatus.data && (
        <Card className="p-5 space-y-2">
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">
            Status da Fila de Processamento (Admin/Owner)
          </h3>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
            <div className="rounded bg-[var(--bg-surface-muted)] p-2.5">
              <p className="text-[var(--text-muted)]">Lembretes pendentes</p>
              <p className="mt-1 font-mono text-base font-bold text-[var(--text-primary)]">
                {workerStatus.data.pending_reminders}
              </p>
            </div>
            <div className="rounded bg-[var(--bg-surface-muted)] p-2.5">
              <p className="text-[var(--text-muted)]">Lembretes enviados</p>
              <p className="mt-1 font-mono text-base font-bold text-[var(--state-completed-fg)]">
                {workerStatus.data.sent_reminders}
              </p>
            </div>
            <div className="rounded bg-[var(--bg-surface-muted)] p-2.5">
              <p className="text-[var(--text-muted)]">Falhas de lembrete</p>
              <p className="mt-1 font-mono text-base font-bold text-[var(--state-overdue-fg)]">
                {workerStatus.data.failed_reminders}
              </p>
            </div>
            <div className="rounded bg-[var(--bg-surface-muted)] p-2.5">
              <p className="text-[var(--text-muted)]">Falhas de entrega</p>
              <p className="mt-1 font-mono text-base font-bold text-[var(--state-overdue-fg)]">
                {workerStatus.data.failed_deliveries}
              </p>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}

