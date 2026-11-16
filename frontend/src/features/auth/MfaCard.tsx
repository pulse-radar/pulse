import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, ShieldCheck } from "lucide-react";
import { useState } from "react";

import { ApiError, apiRequest } from "@/shared/lib/api-client";
import { Button, Card, Input, useToast } from "@/shared/ui";

import type { MfaChallenge } from "./api";

interface MfaStatus {
  enabled: boolean;
  channel: "WHATSAPP" | "EMAIL" | null;
  whatsapp_available: boolean;
  email_available: boolean;
}

const CHANNEL = { WHATSAPP: "WhatsApp", EMAIL: "e-mail" } as const;

/** Profile: turn on/off the 6-digit code at login (WhatsApp or e-mail). */
export function MfaCard({ recommended = false }: { recommended?: boolean }) {
  const qc = useQueryClient();
  const { toast } = useToast();
  const status = useQuery({ queryKey: ["mfa"], queryFn: () => apiRequest<MfaStatus>("/api/v1/auth/mfa") });
  const [challenge, setChallenge] = useState<MfaChallenge | null>(null);
  const [code, setCode] = useState("");
  const [disabling, setDisabling] = useState(false);
  const [password, setPassword] = useState("");
  const fail = (title: string) => (err: unknown) =>
    toast({ type: "error", title, description: err instanceof ApiError ? err.message : "Tente novamente." });

  const setup = useMutation({
    mutationFn: (channel: "WHATSAPP" | "EMAIL") =>
      apiRequest<MfaChallenge>("/api/v1/auth/mfa/setup", { method: "POST", body: JSON.stringify({ channel }) }),
    onSuccess: (c) => {
      setChallenge(c);
      setCode("");
    },
    onError: fail("Não foi possível enviar o código"),
  });
  const confirm = useMutation({
    mutationFn: () =>
      apiRequest<MfaStatus>("/api/v1/auth/mfa/confirm", {
        method: "POST",
        body: JSON.stringify({ challenge_id: challenge?.challenge_id, code }),
      }),
    onSuccess: (s) => {
      qc.setQueryData(["mfa"], s);
      setChallenge(null);
      toast({ type: "success", title: "Verificação em duas etapas ativada", description: `O código chegará por ${CHANNEL[s.channel ?? "EMAIL"]}.` });
    },
    onError: fail("Código não confere"),
  });
  const disable = useMutation({
    mutationFn: () => apiRequest<MfaStatus>("/api/v1/auth/mfa/disable", { method: "POST", body: JSON.stringify({ password }) }),
    onSuccess: (s) => {
      qc.setQueryData(["mfa"], s);
      setDisabling(false);
      setPassword("");
      toast({ type: "success", title: "Verificação em duas etapas desativada" });
    },
    onError: fail("Não foi possível desativar"),
  });

  const s = status.data;
  return (
    <Card>
      <h2 className="flex items-center gap-2 text-base font-bold">
        <ShieldCheck className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
        Verificação em duas etapas
        {s?.enabled && (
          <span className="rounded-full bg-[var(--state-completed-bg)] px-2 py-0.5 text-[11px] font-semibold text-[var(--state-completed-fg)]">Ativa</span>
        )}
      </h2>
      <p className="mt-1 text-sm text-[var(--text-secondary)]">
        Além da senha, o PULSE pede um código de 6 dígitos enviado ao seu WhatsApp ou e-mail ao entrar.
        {recommended && !s?.enabled && " Recomendado para administradores."}
      </p>

      {s?.enabled && !disabling && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <span className="text-sm text-[var(--text-secondary)]">Código por {CHANNEL[s.channel ?? "EMAIL"]}.</span>
          <Button type="button" size="sm" variant="ghost" onClick={() => setDisabling(true)}>
            Desativar
          </Button>
        </div>
      )}
      {s?.enabled && disabling && (
        <form
          className="mt-3 space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (password) disable.mutate();
          }}
        >
          <Input label="Confirme sua senha para desativar" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          <div className="flex justify-end gap-2">
            <Button type="button" size="sm" variant="ghost" onClick={() => setDisabling(false)}>
              Cancelar
            </Button>
            <Button type="submit" size="sm" variant="danger" loading={disable.isPending} disabled={!password}>
              Desativar
            </Button>
          </div>
        </form>
      )}

      {s && !s.enabled && !challenge && (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button type="button" size="sm" disabled={!s.whatsapp_available} loading={setup.isPending && setup.variables === "WHATSAPP"} onClick={() => setup.mutate("WHATSAPP")}>
            Ativar com WhatsApp
          </Button>
          <Button type="button" size="sm" variant="ghost" disabled={!s.email_available} loading={setup.isPending && setup.variables === "EMAIL"} onClick={() => setup.mutate("EMAIL")}>
            Ativar com e-mail
          </Button>
          {!s.whatsapp_available && <p className="w-full text-xs text-[var(--text-muted)]">Para usar o WhatsApp, confirme seu número em “Meu WhatsApp”.</p>}
        </div>
      )}

      {challenge && (
        <form
          className="mt-3 space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (code.length === 6) confirm.mutate();
          }}
        >
          <p className="text-sm text-[var(--text-secondary)]">
            Enviamos um código para {challenge.destination}. Digite-o para confirmar.
          </p>
          <Input
            label="Código"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
          />
          <div className="flex justify-end gap-2">
            <Button type="button" size="sm" variant="ghost" onClick={() => setChallenge(null)}>
              Cancelar
            </Button>
            <Button type="submit" size="sm" loading={confirm.isPending} disabled={code.length !== 6}>
              <KeyRound className="h-4 w-4" aria-hidden="true" />
              Confirmar e ativar
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}
