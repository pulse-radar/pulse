import { CheckCircle2, Download, Share, Smartphone, SquarePlus } from "lucide-react";
import { useEffect, useState } from "react";

import { Button, Card } from "@/shared/ui";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

// The browser fires this once, early; keep it for whoever renders the button later.
let deferred: BeforeInstallPromptEvent | null = null;
const listeners = new Set<() => void>();
if (typeof window !== "undefined") {
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferred = e as BeforeInstallPromptEvent;
    listeners.forEach((l) => l());
  });
  window.addEventListener("appinstalled", () => {
    deferred = null;
    listeners.forEach((l) => l());
  });
}

export function isStandalone(): boolean {
  if (typeof window === "undefined") return false;
  const nav = navigator as Navigator & { standalone?: boolean };
  return window.matchMedia?.("(display-mode: standalone)").matches || nav.standalone === true;
}

export function isIos(): boolean {
  if (typeof navigator === "undefined") return false;
  return /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
}

export function useInstallPrompt() {
  const [, force] = useState(0);
  useEffect(() => {
    const l = () => force((n) => n + 1);
    listeners.add(l);
    return () => {
      listeners.delete(l);
    };
  }, []);
  return {
    canPrompt: deferred !== null,
    installed: isStandalone(),
    ios: isIos(),
    install: async () => {
      if (!deferred) return false;
      await deferred.prompt();
      const { outcome } = await deferred.userChoice;
      deferred = null;
      listeners.forEach((l) => l());
      return outcome === "accepted";
    },
  };
}

/** Profile card: install PULSE on the phone/computer home screen. */
export function InstallAppCard() {
  const { canPrompt, installed, ios, install } = useInstallPrompt();

  return (
    <Card>
      <div className="flex items-start gap-3">
        <img src="/icons/icon-192.png" alt="" className="h-12 w-12 shrink-0 rounded-xl" />
        <div className="min-w-0">
          <h2 className="text-base font-bold">App PULSE</h2>
          <p className="mt-0.5 text-sm text-[var(--text-secondary)]">
            Tenha o PULSE na tela inicial, com ícone próprio e abrindo em tela cheia, sem loja de aplicativos.
          </p>
        </div>
      </div>

      {installed ? (
        <p className="mt-4 flex items-center gap-2 text-sm font-medium text-[var(--state-completed-fg)]">
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          Você já está usando o app instalado.
        </p>
      ) : canPrompt ? (
        <Button type="button" className="mt-4" onClick={() => void install()}>
          <Download className="h-4 w-4" aria-hidden="true" />
          Instalar o app
        </Button>
      ) : ios ? (
        <ol className="mt-4 space-y-2 text-sm text-[var(--text-secondary)]">
          <li className="flex items-center gap-2">
            <span className="font-mono text-xs text-[var(--text-muted)]">1.</span>
            No Safari, toque em <Share className="h-4 w-4 text-[var(--accent-primary)]" aria-label="Compartilhar" /> <strong>Compartilhar</strong>
          </li>
          <li className="flex items-center gap-2">
            <span className="font-mono text-xs text-[var(--text-muted)]">2.</span>
            Escolha <SquarePlus className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" /> <strong>Adicionar à Tela de Início</strong>
          </li>
        </ol>
      ) : (
        <p className="mt-4 flex items-start gap-2 text-sm text-[var(--text-secondary)]">
          <Smartphone className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            No celular Android (Chrome), abra o menu <strong>⋮</strong> e toque em <strong>Instalar app</strong> ou{" "}
            <strong>Adicionar à tela inicial</strong>. No computador, use o ícone de instalar na barra de endereço.
          </span>
        </p>
      )}
    </Card>
  );
}
