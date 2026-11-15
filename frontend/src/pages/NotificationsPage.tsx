import { Bell, CheckCheck, RefreshCw, Settings, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  useMarkAllNotificationsRead,
  useMarkNotificationRead,
  useNotifications,
} from "@/features/notifications/api";
import { Button, Card, EmptyState, Skeleton } from "@/shared/ui";

const TYPE_OPTIONS = [
  { value: "", label: "Todos os tipos" },
  { value: "REMINDER_TODAY", label: "Vence hoje" },
  { value: "REMINDER_OVERDUE", label: "Atrasada" },
  { value: "REMINDER_UPCOMING", label: "Lembrete próximo" },
  { value: "TASK_ASSIGNED", label: "Tarefa atribuída" },
  { value: "DEADLINE_CHANGED", label: "Prazo alterado" },
  { value: "TASK_BLOCKED", label: "Tarefa bloqueada" },
  { value: "TASK_COMPLETED", label: "Tarefa concluída" },
];

export function NotificationsPage() {
  const navigate = useNavigate();
  const [typeFilter, setTypeFilter] = useState("");
  const [unreadOnly, setUnreadOnly] = useState(false);

  const notifs = useNotifications({
    type: typeFilter || undefined,
    unread_only: unreadOnly,
    limit: 50,
  });
  const markRead = useMarkNotificationRead();
  const markAllRead = useMarkAllNotificationsRead();

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-[var(--text-primary)]">
            Central de Notificações
          </h2>
          <p className="text-sm text-[var(--text-secondary)]">
            Lembretes automáticos de prazo, atribuições e alertas operacionais.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(notifs.data?.unread_count ?? 0) > 0 && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => markAllRead.mutate()}
              loading={markAllRead.isPending}
            >
              <CheckCheck className="h-4 w-4" />
              Marcar todas como lidas
            </Button>
          )}
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => navigate("/notifications/preferences")}
          >
            <Settings className="h-4 w-4" />
            Preferências
          </Button>
        </div>
      </div>

      <Card className="p-3.5">
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            aria-label="Filtrar por tipo de notificação"
            className="h-9 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--text-primary)]"
          >
            {TYPE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <label className="inline-flex items-center gap-2 text-sm text-[var(--text-secondary)] cursor-pointer">
            <input
              type="checkbox"
              checked={unreadOnly}
              onChange={(e) => setUnreadOnly(e.target.checked)}
              className="accent-[var(--accent-primary)]"
            />
            Apenas não lidas
          </label>
        </div>
      </Card>

      {notifs.isLoading ? (
        <div className="space-y-2.5">
          <Skeleton className="h-20" />
          <Skeleton className="h-20" />
          <Skeleton className="h-20" />
        </div>
      ) : notifs.isError ? (
        <Card className="p-6">
          <EmptyState
            icon={<ShieldAlert className="h-5 w-5" />}
            title="Erro ao carregar notificações"
            description="Não foi possível buscar sua caixa de notificações."
            action={
              <Button variant="secondary" size="sm" onClick={() => void notifs.refetch()}>
                <RefreshCw className="h-4 w-4" />
                Tentar novamente
              </Button>
            }
          />
        </Card>
      ) : !notifs.data?.items.length ? (
        <Card className="p-6">
          <EmptyState
            icon={<Bell className="h-5 w-5" />}
            title="Tudo em dia"
            description="Nenhuma notificação encontrada para os filtros selecionados."
          />
        </Card>
      ) : (
        <Card className="divide-y divide-[var(--border-subtle)]">
          {notifs.data.items.map((n) => (
            <div
              key={n.id}
              className={`flex flex-wrap items-start justify-between gap-3 p-4 transition-colors ${
                !n.is_read ? "bg-[var(--accent-primary-subtle)]/25" : ""
              }`}
            >
              <button
                type="button"
                onClick={() => {
                  if (!n.is_read) markRead.mutate(n.id);
                  navigate(n.entity_type === "PROJECT" ? "/projects" : "/tasks");
                }}
                className="min-w-0 flex-1 text-left cursor-pointer"
              >
                <div className="flex items-center gap-2">
                  {!n.is_read && (
                    <span className="h-2 w-2 shrink-0 rounded-full bg-[var(--accent-primary)]" />
                  )}
                  <p className="text-sm font-semibold text-[var(--text-primary)]">{n.title}</p>
                  <span className="rounded bg-[var(--bg-surface-muted)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                    {n.type}
                  </span>
                </div>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">{n.message}</p>
                <p className="mt-1 text-xs text-[var(--text-muted)]">
                  {new Intl.DateTimeFormat("pt-BR", {
                    day: "2-digit",
                    month: "short",
                    hour: "2-digit",
                    minute: "2-digit",
                  }).format(new Date(n.created_at))}
                </p>
              </button>

              {!n.is_read && (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => markRead.mutate(n.id)}
                >
                  Marcar como lida
                </Button>
              )}
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}

