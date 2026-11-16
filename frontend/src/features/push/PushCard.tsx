import { BellOff, BellRing, Send, Smartphone } from "lucide-react";
import { useEffect, useState } from "react";

import { ApiError, apiRequest } from "@/shared/lib/api-client";
import { Button, Card, useToast } from "@/shared/ui";

export function urlBase64ToUint8Array(base64: string): Uint8Array<ArrayBuffer> {
  const padded = (base64 + "=".repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(padded);
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

type State = "loading" | "unsupported" | "needs-install" | "blocked" | "off" | "on";

const isIos = () => /iphone|ipad|ipod/i.test(navigator.userAgent);
const isStandalone = () =>
  window.matchMedia?.("(display-mode: standalone)").matches || (navigator as unknown as { standalone?: boolean }).standalone === true;

async function currentSubscription(): Promise<PushSubscription | null> {
  const reg = await navigator.serviceWorker.getRegistration();
  return reg ? reg.pushManager.getSubscription() : null;
}

/** Profile: notifications on this phone/computer, even with PULSE closed (no WhatsApp needed). */
export function PushCard() {
  const { toast } = useToast();
  const [state, setState] = useState<State>("loading");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
    if (!supported) {
      setState(isIos() && !isStandalone() ? "needs-install" : "unsupported");
      return;
    }
    if (Notification.permission === "denied") {
      setState("blocked");
      return;
    }
    currentSubscription()
      .then((sub) => setState(sub ? "on" : "off"))
      .catch(() => setState("off"));
  }, []);

  const fail = (title: string, err: unknown) =>
    toast({ type: "error", title, description: err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Tente novamente." });

  const enable = async () => {
    setBusy(true);
    try {
      const permission = await Notification.requestPermission();
      if (permission !== "granted") {
        setState(permission === "denied" ? "blocked" : "off");
        return;
      }
      const reg = await navigator.serviceWorker.ready;
      const { public_key } = await apiRequest<{ public_key: string; devices: number }>("/api/v1/push");
      const sub =
        (await reg.pushManager.getSubscription()) ??
        (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(public_key) }));
      const json = sub.toJSON() as { endpoint: string; keys: { p256dh: string; auth: string } };
      await apiRequest("/api/v1/push/subscriptions", {
        method: "POST",
        body: JSON.stringify({ endpoint: json.endpoint, p256dh: json.keys.p256dh, auth: json.keys.auth }),
      });
      setState("on");
      toast({ type: "success", title: "Notificações ativadas neste aparelho" });
    } catch (err) {
      fail("Não foi possível ativar", err);
    } finally {
      setBusy(false);
    }
  };

  const disable = async () => {
    setBusy(true);
    try {
      const sub = await currentSubscription();
      if (sub) {
        await apiRequest("/api/v1/push/subscriptions/remove", { method: "POST", body: JSON.stringify({ endpoint: sub.endpoint }) });
        await sub.unsubscribe();
      }
      setState("off");
      toast({ type: "success", title: "Notificações desativadas neste aparelho" });
    } catch (err) {
      fail("Não foi possível desativar", err);
    } finally {
      setBusy(false);
    }
  };

  const test = async () => {
    setBusy(true);
    try {
      const { devices } = await apiRequest<{ devices: number }>("/api/v1/push/test", { method: "POST" });
      toast(
        devices
          ? { type: "success", title: "Enviada!", description: "Deve aparecer em alguns segundos." }
          : { type: "error", title: "Nenhum aparelho recebeu", description: "Desative e ative de novo." },
      );
    } catch (err) {
      fail("Não foi possível enviar", err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <h2 className="flex items-center gap-2 text-base font-bold">
        <Smartphone className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
        Notificações neste aparelho
      </h2>
      <p className="mt-1 text-sm text-[var(--text-secondary)]">
        Lembretes de prazo, tarefas atribuídas e aprovações aparecem no celular ou computador, mesmo com o PULSE fechado — sem
        depender do WhatsApp.
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {state === "on" && (
          <>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--state-completed-bg)] px-2.5 py-1 text-xs font-semibold text-[var(--state-completed-fg)]">
              <BellRing className="h-3.5 w-3.5" aria-hidden="true" />
              Ativadas
            </span>
            <Button type="button" size="sm" variant="ghost" loading={busy} onClick={test}>
              <Send className="h-4 w-4" aria-hidden="true" />
              Enviar teste
            </Button>
            <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={disable}>
              <BellOff className="h-4 w-4" aria-hidden="true" />
              Desativar
            </Button>
          </>
        )}
        {state === "off" && (
          <Button type="button" size="sm" loading={busy} onClick={enable}>
            <BellRing className="h-4 w-4" aria-hidden="true" />
            Ativar notificações
          </Button>
        )}
        {state === "blocked" && (
          <p className="text-sm text-[var(--state-today-fg)]">
            As notificações estão bloqueadas para o PULSE neste navegador. Libere em Configurações do site (ícone de cadeado ao lado do
            endereço) e volte aqui.
          </p>
        )}
        {state === "needs-install" && (
          <p className="text-sm text-[var(--text-secondary)]">
            No iPhone, primeiro instale o PULSE na tela de início (Compartilhar → Adicionar à Tela de Início) e abra por lá.
          </p>
        )}
        {state === "unsupported" && (
          <p className="text-sm text-[var(--text-muted)]">Este navegador não aceita notificações. Use o Chrome, Edge, Firefox ou o app instalado.</p>
        )}
      </div>
    </Card>
  );
}
