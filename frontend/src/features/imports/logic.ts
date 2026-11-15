import type { TaskPriority, TaskStatus } from "@/features/tasks/types";

import type { FieldSource, ImportItem, ImportSourceType, ImportStatus, ImportWarning } from "./types";

export type ImportStep = "source" | "configure" | "analysis" | "review" | "confirm" | "result";

export const STEPS: { key: ImportStep; label: string; short: string }[] = [
  { key: "source", label: "Origem", short: "Origem" },
  { key: "configure", label: "Configuração", short: "Config." },
  { key: "analysis", label: "Análise", short: "Análise" },
  { key: "review", label: "Revisão", short: "Revisão" },
  { key: "confirm", label: "Confirmação", short: "Confirmar" },
  { key: "result", label: "Resultado", short: "Resultado" },
];

export function isPollingStatus(status: ImportStatus): boolean {
  return status === "UPLOADED" || status === "PROCESSING" || status === "IMPORTING";
}

export function isTabular(source: ImportSourceType): boolean {
  return source === "XLSX" || source === "CSV";
}

/** Server state is the source of truth; the step is derived from it (survives reloads). */
export function stepForStatus(status: ImportStatus, wantsConfirm: boolean): ImportStep {
  switch (status) {
    case "UPLOADED":
    case "PROCESSING":
      return "analysis";
    case "CONFIGURATION_REQUIRED":
      return "configure";
    case "REVIEW_REQUIRED":
    case "READY_TO_IMPORT":
      return wantsConfirm ? "confirm" : "review";
    case "IMPORTING":
      return "confirm";
    case "COMPLETED":
    case "COMPLETED_WITH_ERRORS":
    case "CANCELLED":
      return "result";
    case "FAILED":
      return "analysis";
    default:
      return "source";
  }
}

export const ACCEPTED_EXTENSIONS: Record<string, ImportSourceType> = {
  ".xlsx": "XLSX",
  ".csv": "CSV",
  ".pdf": "PDF",
};

/** Client-side pre-check for fast feedback only. The backend re-validates by content. */
export function precheckFile(file: File, maxMb: number): string | null {
  const name = file.name.toLowerCase();
  const ext = name.slice(name.lastIndexOf("."));
  if (!ACCEPTED_EXTENSIONS[ext]) {
    return "Formato não suportado. Envie XLSX, CSV ou PDF — ou cole o texto.";
  }
  if (file.size === 0) return "O arquivo está vazio.";
  if (file.size > maxMb * 1024 * 1024) return `O arquivo excede o limite de ${maxMb} MB.`;
  return null;
}

export function formatBytes(bytes: number | null | undefined): string {
  if (!bytes) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** "2026-11-20" -> "sexta-feira, 20 de novembro de 2026" (no timezone shift). */
export function formatFullDate(isoDate: string | null | undefined): string {
  if (!isoDate) return "";
  const [y, m, d] = isoDate.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d, 12));
  return new Intl.DateTimeFormat("pt-BR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(dt);
}

export function formatShortDate(isoDate: string | null | undefined): string {
  if (!isoDate) return "";
  const [y, m, d] = isoDate.split("-");
  return `${d}/${m}/${y}`;
}

export function formatTime(t: string | null | undefined): string {
  return t ? t.slice(0, 5) : "";
}

export const SOURCE_META: Record<FieldSource, { label: string; tone: "ok" | "info" | "warn" | "danger" | "muted" | "user"; hint: string }> = {
  EXTRACTED: { label: "Extraído", tone: "ok", hint: "Valor presente no conteúdo original." },
  INFERRED: { label: "Interpretado", tone: "info", hint: "Derivado por regra (ex.: \"amanhã\"). Confira." },
  SUGGESTED: { label: "Sugestão", tone: "warn", hint: "Sugestão, não um dado confirmado." },
  AMBIGUOUS: { label: "Ambíguo", tone: "danger", hint: "Há mais de uma leitura possível. Confirme." },
  MISSING: { label: "Ausente", tone: "muted", hint: "Não informado no conteúdo." },
  USER: { label: "Confirmado", tone: "user", hint: "Definido ou confirmado por você." },
};

export const PRIORITY_LABELS: Record<TaskPriority, string> = {
  LOW: "Baixa",
  MEDIUM: "Média",
  HIGH: "Alta",
  URGENT: "Urgente",
};

export const STATUS_LABELS: Record<TaskStatus, string> = {
  TODO: "A fazer",
  IN_PROGRESS: "Em andamento",
  IN_REVIEW: "Em revisão",
  BLOCKED: "Bloqueada",
  DONE: "Concluída",
  CANCELLED: "Cancelada",
};

export function itemSeverity(item: Pick<ImportItem, "warnings">): "error" | "warning" | "ok" {
  if (item.warnings.some((w) => w.severity === "error")) return "error";
  if (item.warnings.some((w) => w.severity === "warning")) return "warning";
  return "ok";
}

export function visibleWarnings(warnings: ImportWarning[]): ImportWarning[] {
  const order = { error: 0, warning: 1, info: 2 } as const;
  return [...warnings].sort((a, b) => order[a.severity] - order[b.severity]);
}

export type ReviewFilter = "all" | "errors" | "warnings" | "complete" | "unselected";

export function filterItems(items: ImportItem[], filter: ReviewFilter): ImportItem[] {
  switch (filter) {
    case "errors":
      return items.filter((i) => itemSeverity(i) === "error");
    case "warnings":
      return items.filter((i) => itemSeverity(i) === "warning");
    case "complete":
      return items.filter((i) => itemSeverity(i) === "ok");
    case "unselected":
      return items.filter((i) => !i.selected);
    default:
      return items;
  }
}

/** One idempotency key per job, persisted so a reload + retry never double-imports. */
export function getConfirmKey(jobId: string): string {
  const storageKey = `pulse-import-confirm:${jobId}`;
  try {
    const existing = window.sessionStorage.getItem(storageKey);
    if (existing) return existing;
  } catch {
    /* storage unavailable: fall through */
  }
  const key =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? `imp-${crypto.randomUUID()}`
      : `imp-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
  try {
    window.sessionStorage.setItem(storageKey, key);
  } catch {
    /* ignore */
  }
  return key;
}

export const STATUS_COPY: Record<ImportStatus, string> = {
  UPLOADED: "Arquivo recebido — lendo a estrutura…",
  CONFIGURATION_REQUIRED: "Configure a aba e as colunas",
  PROCESSING: "Analisando o conteúdo…",
  REVIEW_REQUIRED: "Revisão necessária",
  READY_TO_IMPORT: "Pronto para importar",
  IMPORTING: "Criando tarefas…",
  COMPLETED: "Importação concluída",
  COMPLETED_WITH_ERRORS: "Importação concluída com falhas",
  FAILED: "Não foi possível processar",
  CANCELLED: "Importação cancelada",
};
