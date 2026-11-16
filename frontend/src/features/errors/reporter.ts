import { env } from "@/shared/config/env";

const MAX_PER_SESSION = 15;
const NOISE = /chrome-extension:|moz-extension:|runtime\.lastError|ResizeObserver loop|Failed to fetch|NetworkError|Load failed|AbortError/i;
const sent = new Set<string>();
let count = 0;

function release(): string | undefined {
  return document.querySelector<HTMLMetaElement>('meta[name="pulse-build"]')?.content || undefined;
}

/** Sends an error to the PULSE error log (deduped per page load, never throws). */
export function reportError(error: unknown, extra?: { stack?: string }): void {
  try {
    const err = error instanceof Error ? error : new Error(typeof error === "string" ? error : JSON.stringify(error));
    const message = `${err.name && err.name !== "Error" ? `${err.name}: ` : ""}${err.message || "Erro sem mensagem"}`.slice(0, 2000);
    const stack = (extra?.stack ?? err.stack ?? "").slice(0, 8000) || undefined;
    if (NOISE.test(`${message}\n${stack ?? ""}`)) return;
    const key = message;
    if (sent.has(key) || count >= MAX_PER_SESSION) return;
    sent.add(key);
    count += 1;
    void fetch(`${env.apiUrl}/api/v1/errors`, {
      method: "POST",
      credentials: "include",
      keepalive: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, stack, url: location.pathname.slice(0, 500), release: release() }),
    }).catch(() => undefined);
  } catch {
    /* reporting must never break the app */
  }
}

let installed = false;

/** Global listeners: uncaught errors and unhandled promise rejections. */
export function installErrorReporter(): void {
  if (installed || typeof window === "undefined") return;
  installed = true;
  window.addEventListener("error", (e) => {
    if (e.filename && !e.filename.startsWith(location.origin)) return; // third-party scripts / extensions
    reportError(e.error ?? e.message);
  });
  window.addEventListener("unhandledrejection", (e) => reportError(e.reason));
}

/** Tests only. */
export function resetReporter(): void {
  sent.clear();
  count = 0;
}
