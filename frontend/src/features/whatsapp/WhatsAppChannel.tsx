import { CheckCircle2, MessageCircle, Smartphone, Trash2 } from "lucide-react";
import { useState } from "react";

import { useUpdateNotificationPreferences } from "@/features/notifications/api";
import { ApiError } from "@/shared/lib/api-client";
import { Button, Input, useToast } from "@/shared/ui";

import { useRemoveWhatsAppPhone, useRequestWhatsAppCode, useVerifyWhatsAppCode, useWhatsAppMe } from "./api";

const errorMessage = (err: unknown) => (err instanceof ApiError ? err.message : "Tente novamente.");

/** WhatsApp delivery channel: confirm a number by code, then opt in/out of reminders. */
export function WhatsAppChannel({ enabled }: { enabled: boolean }) {
  const { toast } = useToast();
  const me = useWhatsAppMe();
  const requestCode = useRequestWhatsAppCode();
  const verify = useVerifyWhatsAppCode();
  const remove = useRemoveWhatsAppPhone();
  const updatePrefs = useUpdateNotificationPreferences();

  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (me.isLoading || !me.data) return null;
  const data = me.data;

  const shell = (children: React.ReactNode, badge: React.ReactNode) => (
    <div className="rounded-[var(--radius-sm)] border border-[var(--border-subtle)] px-3 py-3">
      <div className="flex items-center justify-between gap-3">
        <span className="flex items-center gap-2.5 font-medium text-[var(--text-primary)]">
          <MessageCircle className="h-4 w-4 text-emerald-500" aria-hidden="true" />
          WhatsApp
        </span>
        {badge}
      </div>
      {children}
    </div>
  );

  if (!data.enabled) {
    return shell(
      <p className="mt-1.5 text-xs text-[var(--text-muted)]">O envio por WhatsApp ainda não foi ativado neste servidor.</p>,
      <span className="text-xs text-[var(--text-muted)]">Indisponível</span>,
    );
  }

  if (!data.individual_allowed) {
    return shell(
      <p className="mt-1.5 text-xs text-[var(--text-muted)]">
        Seu acesso neste espaço é somente leitura: os lembretes no WhatsApp chegam pelo grupo do seu time ou
        projeto.
      </p>,
      <span className="text-xs text-[var(--text-muted)]">Pelo grupo</span>,
    );
  }

  const sendCode = () => {
    setError(null);
    requestCode.mutate(phone, {
      onSuccess: (res) => {
        setSentTo(res.phone);
        setCode("");
      },
      onError: (err) => setError(errorMessage(err)),
    });
  };

  const confirm = () => {
    setError(null);
    verify.mutate(code, {
      onSuccess: () => {
        setSentTo(null);
        setPhone("");
        toast({ type: "success", title: "WhatsApp confirmado", description: "Seus lembretes também chegarão por lá." });
      },
      onError: (err) => setError(errorMessage(err)),
    });
  };

  if (data.verified) {
    const toggle = (next: boolean) =>
      updatePrefs.mutate(
        { whatsapp_enabled: next },
        {
          onSuccess: () => toast({ type: "success", title: next ? "Lembretes no WhatsApp ativados" : "Lembretes no WhatsApp desativados" }),
          onError: (err) => toast({ type: "error", title: "Não foi possível salvar", description: errorMessage(err) }),
        },
      );
    return shell(
      <div className="mt-3 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <span className="flex items-center gap-2 text-[var(--text-secondary)]">
            <CheckCircle2 className="h-4 w-4 text-emerald-500" aria-hidden="true" />
            Número confirmado: <strong className="font-mono text-[var(--text-primary)]">{data.phone}</strong>
          </span>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            loading={remove.isPending}
            onClick={() => remove.mutate(undefined, { onSuccess: () => toast({ type: "success", title: "Número removido" }) })}
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            Remover número
          </Button>
        </div>
        <label className="flex cursor-pointer items-center gap-2.5 text-sm text-[var(--text-primary)]">
          <input
            type="checkbox"
            checked={enabled}
            disabled={updatePrefs.isPending}
            onChange={(e) => toggle(e.target.checked)}
            className="accent-[var(--accent-primary)]"
          />
          Receber lembretes de prazo e novas atribuições no WhatsApp
        </label>
        <div className="rounded-[var(--radius-sm)] bg-[var(--bg-surface-muted)] px-3 py-2.5 text-xs text-[var(--text-secondary)]">
          <p className="font-semibold text-[var(--text-primary)]">Crie tarefas pelo WhatsApp</p>
          <p className="mt-1">
            Responda na conversa em que recebeu o código, por exemplo:{" "}
            <em>“dia 10/12 reunião às 14h na sala de reunião”</em>. Envie <strong>hoje</strong> para ver suas
            tarefas, <strong>desfazer</strong> para apagar a última ou <strong>ajuda</strong>.
          </p>
          <p className="mt-1">
            📎 Mande uma <strong>foto ou documento com legenda</strong> para criar a tarefa já com o anexo, ou
            responda em cima de um lembrete para anexar naquela tarefa.
          </p>
        </div>
        {!data.available && (
          <p className="rounded-[var(--radius-sm)] bg-[var(--state-today-bg)] px-3 py-2 text-xs text-[var(--state-today-fg)]">
            O envio está pausado no momento. Os lembretes ficam guardados e saem assim que a conexão voltar.
          </p>
        )}
      </div>,
      <span className="rounded bg-[var(--state-completed-bg)] px-2 py-0.5 text-xs font-medium text-[var(--state-completed-fg)]">
        {enabled ? "Ativo" : "Pausado"}
      </span>,
    );
  }

  return shell(
    <div className="mt-3 space-y-3">
      {sentTo ? (
        <div className="space-y-3">
          <p className="text-xs text-[var(--text-secondary)]">
            Enviamos um código de 6 dígitos para <strong className="font-mono">{sentTo}</strong> pelo WhatsApp.
          </p>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
            <div className="flex-1">
              <Input
                label="Código recebido"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                placeholder="000000"
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    if (code.length === 6) confirm();
                  }
                }}
                className="font-mono tracking-[0.4em]"
              />
            </div>
            <Button type="button" onClick={confirm} loading={verify.isPending} disabled={code.length !== 6}>
              Confirmar
            </Button>
          </div>
          <button
            type="button"
            onClick={() => setSentTo(null)}
            className="text-xs text-[var(--text-muted)] underline-offset-2 hover:text-[var(--text-primary)] hover:underline cursor-pointer"
          >
            Trocar número ou reenviar
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-xs text-[var(--text-secondary)]">
            Receba os lembretes de prazo direto no seu WhatsApp. Confirme seu número com um código.
          </p>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
            <div className="flex-1">
              <Input
                label="Seu número de WhatsApp"
                type="tel"
                inputMode="tel"
                autoComplete="tel"
                placeholder="(11) 98765-4321"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    if (phone.replace(/\D/g, "").length >= 10 && data.available) sendCode();
                  }
                }}
              />
            </div>
            <Button type="button" onClick={sendCode} loading={requestCode.isPending} disabled={phone.replace(/\D/g, "").length < 10 || !data.available}>
              <Smartphone className="h-4 w-4" aria-hidden="true" />
              Enviar código
            </Button>
          </div>
          {!data.available && (
            <p className="text-xs text-[var(--text-muted)]">O envio por WhatsApp está temporariamente indisponível.</p>
          )}
        </div>
      )}
      {error && (
        <p role="alert" className="text-xs text-[var(--state-today-fg)]">
          {error}
        </p>
      )}
    </div>,
    <span className="text-xs text-[var(--text-muted)]">Não configurado</span>,
  );
}
