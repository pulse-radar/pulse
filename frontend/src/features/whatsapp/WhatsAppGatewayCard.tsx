import { Link2, LogOut, QrCode, RefreshCw, Send, ShieldAlert } from "lucide-react";
import { useState } from "react";

import { ApiError } from "@/shared/lib/api-client";
import { Button, Card, Input, Skeleton, useToast } from "@/shared/ui";

import { useGatewayConnect, useGatewayLogout, useGatewayStatus, useGatewayTest, type GatewayState } from "./api";

const STATE_LABEL: Record<GatewayState, { label: string; tone: string }> = {
  disabled: { label: "Desativado", tone: "bg-[var(--bg-surface-muted)] text-[var(--text-muted)]" },
  idle: { label: "Não conectado", tone: "bg-[var(--bg-surface-muted)] text-[var(--text-secondary)]" },
  connecting: { label: "Conectando…", tone: "bg-[var(--state-upcoming-bg)] text-[var(--state-upcoming-fg)]" },
  pairing: { label: "Aguardando leitura do QR", tone: "bg-[var(--state-today-bg)] text-[var(--state-today-fg)]" },
  connected: { label: "Conectado", tone: "bg-[var(--state-completed-bg)] text-[var(--state-completed-fg)]" },
  logged_out: { label: "Desconectado pelo celular", tone: "bg-[var(--state-overdue-bg)] text-[var(--state-overdue-fg)]" },
  error: { label: "Com problema", tone: "bg-[var(--state-overdue-bg)] text-[var(--state-overdue-fg)]" },
};

const QR_TTL_MS = 60_000;

/** Platform admin only: pair the WhatsApp number that sends every reminder. */
export function WhatsAppGatewayCard() {
  const { toast } = useToast();
  const status = useGatewayStatus(true);
  const connect = useGatewayConnect();
  const logout = useGatewayLogout();
  const test = useGatewayTest();
  const [testPhone, setTestPhone] = useState("");

  const fail = (title: string) => (err: unknown) =>
    toast({ type: "error", title, description: err instanceof ApiError ? err.message : "Tente novamente." });

  if (status.isLoading) return <Skeleton className="h-40" />;
  if (status.isError || !status.data) {
    const msg = status.error instanceof ApiError ? status.error.message : "Não foi possível consultar o status.";
    return (
      <Card>
        <h2 className="text-base font-bold">WhatsApp da plataforma</h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">{msg}</p>
      </Card>
    );
  }

  const s = status.data;
  const meta = STATE_LABEL[s.state] ?? STATE_LABEL.error;
  const qrExpired = s.qr_generated_at ? Date.now() - new Date(s.qr_generated_at).getTime() > QR_TTL_MS : false;
  const showQr = s.state === "pairing" && s.qr_svg && !qrExpired;

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-bold">WhatsApp da plataforma</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Número que envia os lembretes de todos os espaços de trabalho. Visível só para o administrador.
          </p>
        </div>
        <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${meta.tone}`}>{meta.label}</span>
      </div>

      {s.phone && (
        <p className="mt-3 text-sm text-[var(--text-secondary)]">
          Número conectado: <strong className="font-mono text-[var(--text-primary)]">{s.phone}</strong>
        </p>
      )}
      {s.last_error && s.state !== "connected" && (
        <p className="mt-3 flex items-start gap-2 rounded-[var(--radius-sm)] bg-[var(--state-overdue-bg)] px-3 py-2 text-xs text-[var(--state-overdue-fg)]">
          <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          {s.last_error}
        </p>
      )}

      {showQr && (
        <div className="mt-4 flex flex-col items-center gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-4 sm:flex-row sm:items-start">
          <img src={s.qr_svg ?? ""} alt="QR Code para conectar o WhatsApp" className="h-56 w-56 rounded-lg bg-white p-1" />
          <ol className="list-decimal space-y-1.5 pl-5 text-sm text-[var(--text-secondary)]">
            <li>No celular do número remetente, abra o WhatsApp.</li>
            <li>
              Toque em <strong>⋮ / Configurações → Aparelhos conectados</strong>.
            </li>
            <li>
              Toque em <strong>Conectar um aparelho</strong> e aponte a câmera para este código.
            </li>
            <li className="text-xs text-[var(--text-muted)]">O código muda sozinho a cada ~20 segundos.</li>
          </ol>
        </div>
      )}

      <div className="mt-4 flex flex-wrap gap-2">
        {s.state !== "connected" && (
          <Button
            type="button"
            loading={connect.isPending}
            onClick={() => connect.mutate(undefined, { onError: fail("Não foi possível iniciar a conexão") })}
          >
            {s.state === "pairing" ? <RefreshCw className="h-4 w-4" aria-hidden="true" /> : <QrCode className="h-4 w-4" aria-hidden="true" />}
            {s.state === "pairing" ? "Gerar novo QR Code" : "Conectar WhatsApp"}
          </Button>
        )}
        {(s.state === "connected" || s.state === "pairing" || s.state === "error") && (
          <Button
            type="button"
            variant="secondary"
            loading={logout.isPending}
            onClick={() => {
              if (window.confirm("Desconectar o número? Os lembretes por WhatsApp param até conectar de novo.")) {
                logout.mutate(undefined, { onError: fail("Não foi possível desconectar") });
              }
            }}
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            Desconectar
          </Button>
        )}
      </div>

      {s.state === "connected" && (
        <form
          className="mt-5 flex flex-col gap-2 border-t border-[var(--border-subtle)] pt-4 sm:flex-row sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            test.mutate(testPhone, {
              onSuccess: () => toast({ type: "success", title: "Mensagem de teste enviada" }),
              onError: fail("O teste falhou"),
            });
          }}
        >
          <div className="flex-1">
            <Input
              label="Enviar mensagem de teste para"
              type="tel"
              placeholder="(11) 98765-4321"
              value={testPhone}
              onChange={(e) => setTestPhone(e.target.value)}
            />
          </div>
          <Button type="submit" variant="secondary" loading={test.isPending} disabled={testPhone.replace(/\D/g, "").length < 10}>
            <Send className="h-4 w-4" aria-hidden="true" />
            Testar
          </Button>
        </form>
      )}

      <p className="mt-4 flex items-start gap-2 text-xs text-[var(--text-muted)]">
        <Link2 className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        Conexão não oficial (WhatsApp Web). Use um número dedicado ao PULSE: envios em massa podem levar a bloqueio.
      </p>
    </Card>
  );
}
