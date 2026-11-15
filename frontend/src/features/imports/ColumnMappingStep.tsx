import { ArrowLeft, Columns3, Sparkles, Table2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { useProjects } from "@/features/tasks/api";
import { cn } from "@/shared/lib/cn";
import { Button, Card } from "@/shared/ui";

import { useAnalyzeImport } from "./api";
import type { AnalyzePayload, DateFormat, ImportCapabilities, ImportJob, PulseField, SheetPreview } from "./types";
import { Field, fieldClass } from "./ui";

/** Mirrors the backend header normalization (extractors._normalize_headers). */
export function headersFromRow(row: string[], width: number): string[] {
  const seen = new Map<string, number>();
  const out: string[] = [];
  for (let i = 0; i < width; i++) {
    let name = (row[i] ?? "").split(/\s+/).filter(Boolean).join(" ").slice(0, 80) || `Coluna ${i + 1}`;
    const count = seen.get(name);
    if (count) {
      seen.set(name, count + 1);
      name = `${name} (${count + 1})`;
    } else {
      seen.set(name, 1);
    }
    out.push(name);
  }
  return out;
}

export function mappingErrors(mapping: Record<string, PulseField | null>): string[] {
  const targets = Object.values(mapping).filter(Boolean) as PulseField[];
  const errors: string[] = [];
  if (!targets.includes("title")) errors.push("Selecione a coluna que contém o título das tarefas.");
  const dup = targets.find((t, i) => targets.indexOf(t) !== i);
  if (dup) errors.push("Cada campo do PULSE só pode receber uma coluna.");
  return errors;
}

/**
 * Default sheet = the one that most looks like a task list (a title column was
 * recognized, then more mapped columns, then more rows) — not simply the first tab.
 */
export function bestSheet(sheets: SheetPreview[]): SheetPreview | undefined {
  const score = (s: SheetPreview) => {
    const mapped = Object.values(s.suggested_mapping).filter(Boolean);
    return [s.row_count > 0 ? 1 : 0, mapped.includes("title") ? 1 : 0, mapped.length, s.row_count];
  };
  return [...sheets].sort((a, b) => {
    const sa = score(a);
    const sb = score(b);
    for (let i = 0; i < sa.length; i++) if (sa[i] !== sb[i]) return sb[i] - sa[i];
    return 0;
  })[0];
}

const FALLBACK_FIELDS: { key: PulseField; label: string }[] = [
  { key: "title", label: "Título" },
  { key: "description", label: "Descrição" },
  { key: "project", label: "Projeto" },
  { key: "assignee", label: "Responsável" },
  { key: "priority", label: "Prioridade" },
  { key: "status", label: "Status" },
  { key: "start_date", label: "Início" },
  { key: "due_date", label: "Vencimento" },
  { key: "due_time", label: "Horário" },
  { key: "checklist", label: "Checklist" },
  { key: "labels", label: "Etiquetas" },
  { key: "notes", label: "Observações" },
];

export interface ColumnMappingStepProps {
  job: ImportJob;
  capabilities?: ImportCapabilities;
  onRestart: () => void;
}

export function ColumnMappingStep({ job, capabilities, onRestart }: ColumnMappingStepProps) {
  const analyze = useAnalyzeImport(job.id);
  const projects = useProjects();
  const fields = capabilities?.pulse_fields ?? FALLBACK_FIELDS;
  const previous = (job.options ?? {}) as Partial<AnalyzePayload>;

  const [sheetName, setSheetName] = useState<string>(
    (previous.sheet_name as string | undefined) ?? bestSheet(job.sheets)?.name ?? job.sheets[0]?.name ?? "",
  );
  const sheet: SheetPreview | undefined = job.sheets.find((s) => s.name === sheetName);
  const [headerRow, setHeaderRow] = useState<number>(sheet?.header_row ?? 1);
  const [dateFormat, setDateFormat] = useState<DateFormat>((previous.date_format as DateFormat) ?? "DMY");
  const [delimiter, setDelimiter] = useState<string>(job.delimiter ?? ";");
  const [projectId, setProjectId] = useState<string>(job.default_project_id ?? "");
  const [error, setError] = useState<string | null>(null);

  // Columns depend on the header row the user picks ("corrigir o cabeçalho").
  const { headers, samples } = useMemo(() => {
    if (!sheet) return { headers: [] as string[], samples: [] as string[][] };
    if (headerRow === sheet.header_row || !sheet.top_rows.length) {
      return { headers: sheet.headers, samples: sheet.sample_rows };
    }
    const width = Math.max(...sheet.top_rows.map((r) => r.length), 0);
    const row = sheet.top_rows[headerRow - 1] ?? [];
    return {
      headers: headersFromRow(row, width),
      samples: sheet.top_rows.slice(headerRow, headerRow + 5).filter((r) => r.some((c) => c)),
    };
  }, [sheet, headerRow]);

  const [mapping, setMapping] = useState<Record<string, PulseField | null>>({});
  useEffect(() => {
    if (!sheet) return;
    const prior = previous.sheet_name === sheet.name ? (previous.column_mapping as Record<string, PulseField | null>) : undefined;
    const base = headerRow === sheet.header_row ? (prior ?? sheet.suggested_mapping) : {};
    setMapping(Object.fromEntries(headers.map((h) => [h, base[h] ?? null])));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sheetName, headers.join("|")]);

  useEffect(() => {
    if (sheet) setHeaderRow(sheet.header_row);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sheetName]);

  const errors = mappingErrors(mapping);
  const usedFields = new Set(Object.values(mapping).filter(Boolean));
  const mappedCount = Object.values(mapping).filter(Boolean).length;
  const maxHeaderRow = Math.max(1, Math.min(10, sheet?.top_rows.length ?? 1));

  const submit = () => {
    setError(null);
    if (errors.length) {
      setError(errors[0]);
      return;
    }
    analyze.mutate(
      {
        sheet_name: job.source_type === "XLSX" ? sheetName : null,
        header_row: headerRow,
        column_mapping: mapping,
        delimiter: job.source_type === "CSV" ? (delimiter as AnalyzePayload["delimiter"]) : null,
        date_format: dateFormat,
        default_project_id: projectId || null,
        clear_default_project: !projectId,
      },
      { onError: (e) => setError(e instanceof Error ? e.message : "Não foi possível iniciar a análise.") },
    );
  };

  return (
    <div className="space-y-4">
      <Card className="space-y-5 p-4 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="font-[var(--font-display)] text-lg font-bold text-[var(--text-primary)]">
              Configure a leitura
            </h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Sugerimos correspondências pelo nome das colunas. Confira e ajuste antes de analisar.
            </p>
          </div>
          <span className="max-w-full truncate rounded-[var(--radius-full)] bg-[var(--bg-surface-muted)] px-2.5 py-1 text-xs text-[var(--text-secondary)]">
            {job.original_filename}
          </span>
        </div>

        {job.source_type === "XLSX" && (
          <fieldset>
            <legend className="text-xs font-medium text-[var(--text-secondary)]">Aba da planilha</legend>
            <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {job.sheets.map((s) => (
                <button
                  key={s.name}
                  type="button"
                  disabled={s.row_count === 0}
                  aria-pressed={sheetName === s.name}
                  onClick={() => setSheetName(s.name)}
                  className={cn(
                    "flex min-h-14 items-center gap-3 rounded-[var(--radius-md)] border px-3 py-2 text-left transition-colors cursor-pointer disabled:cursor-not-allowed disabled:opacity-50",
                    sheetName === s.name
                      ? "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)]"
                      : "border-[var(--border-subtle)] hover:bg-[var(--bg-surface-hover)]",
                  )}
                >
                  <Table2 className="h-4 w-4 shrink-0 text-[var(--text-secondary)]" aria-hidden="true" />
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-semibold text-[var(--text-primary)]">{s.name}</span>
                    <span className="block text-[11px] text-[var(--text-muted)]">
                      {s.row_count === 0 ? "Sem dados" : `${s.row_count} linha${s.row_count === 1 ? "" : "s"} · ${s.headers.length} colunas`}
                    </span>
                  </span>
                </button>
              ))}
            </div>
          </fieldset>
        )}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Linha do cabeçalho" htmlFor="map-header-row" hint="Ajuste se o cabeçalho não estiver na linha detectada.">
            <select id="map-header-row" className={fieldClass} value={headerRow} onChange={(e) => setHeaderRow(Number(e.target.value))}>
              {Array.from({ length: maxHeaderRow }, (_, i) => i + 1).map((n) => (
                <option key={n} value={n}>
                  Linha {n}
                  {sheet?.header_row === n ? " (detectada)" : ""}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Formato de data" htmlFor="map-date-format" hint="Usado para datas digitadas como texto.">
            <select id="map-date-format" className={fieldClass} value={dateFormat} onChange={(e) => setDateFormat(e.target.value as DateFormat)}>
              <option value="DMY">DD/MM/AAAA (Brasil)</option>
              <option value="MDY">MM/DD/AAAA (EUA)</option>
              <option value="YMD">AAAA-MM-DD (ISO)</option>
            </select>
          </Field>
          {job.source_type === "CSV" && (
            <Field label="Separador" htmlFor="map-delimiter" hint={job.encoding ? `Codificação: ${job.encoding}` : undefined}>
              <select id="map-delimiter" className={fieldClass} value={delimiter} onChange={(e) => setDelimiter(e.target.value)}>
                <option value=";">Ponto e vírgula ( ; )</option>
                <option value=",">Vírgula ( , )</option>
                <option value={"\t"}>Tabulação</option>
                <option value="|">Barra vertical ( | )</option>
              </select>
            </Field>
          )}
          <Field label="Projeto de destino" htmlFor="map-project">
            <select id="map-project" className={fieldClass} value={projectId} onChange={(e) => setProjectId(e.target.value)}>
              <option value="">Sem projeto</option>
              {projects.data?.items.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </Field>
        </div>
        {job.source_type === "CSV" && job.delimiter && delimiter !== job.delimiter && (
          <p className="text-xs text-[var(--state-upcoming-fg)]">
            Separador diferente do detectado: as colunas serão relidas na análise; confira o resultado na revisão.
          </p>
        )}
        {job.warnings.length > 0 && (
          <ul className="space-y-1 text-xs text-[var(--state-upcoming-fg)]">
            {job.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="p-4 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-semibold tracking-normal text-[var(--text-primary)]">
            <Columns3 className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
            Mapeamento de colunas
          </h3>
          <span className="text-xs text-[var(--text-muted)]">
            {mappedCount} de {headers.length} colunas mapeadas
          </span>
        </div>
        <ul className="mt-4 grid grid-cols-1 gap-2 md:grid-cols-2">
          {headers.map((h, colIdx) => {
            const value = mapping[h] ?? "";
            const colSamples = samples.map((r) => r[colIdx]).filter(Boolean).slice(0, 3);
            return (
              <li
                key={`${h}-${colIdx}`}
                className={cn(
                  "flex flex-col gap-2 rounded-[var(--radius-md)] border p-3",
                  value ? "border-[var(--border-default)] bg-[var(--bg-surface)]" : "border-[var(--border-subtle)] bg-[var(--bg-surface-muted)]/40",
                )}
              >
                <div className="flex min-w-0 items-baseline justify-between gap-2">
                  <span className="truncate text-sm font-semibold text-[var(--text-primary)]" title={h}>
                    {h}
                  </span>
                  <span className="shrink-0 text-[10px] uppercase tracking-wide text-[var(--text-muted)]">Coluna {colIdx + 1}</span>
                </div>
                <p className="min-h-4 truncate font-mono text-[11px] text-[var(--text-muted)]" title={colSamples.join(" · ")}>
                  {colSamples.length ? colSamples.join(" · ") : "sem amostras"}
                </p>
                <select
                  aria-label={`Campo do PULSE para a coluna ${h}`}
                  className={fieldClass}
                  value={value}
                  onChange={(e) => setMapping((m) => ({ ...m, [h]: (e.target.value || null) as PulseField | null }))}
                >
                  <option value="">Ignorar coluna</option>
                  {fields.map((f) => (
                    <option key={f.key} value={f.key} disabled={usedFields.has(f.key) && value !== f.key}>
                      {f.label}
                      {f.key === "title" ? " *" : ""}
                    </option>
                  ))}
                </select>
              </li>
            );
          })}
        </ul>
      </Card>

      {error && (
        <p role="alert" className="rounded-[var(--radius-sm)] bg-[var(--state-today-bg)] px-3 py-2 text-sm text-[var(--state-today-fg)]">
          {error}
        </p>
      )}

      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-between">
        <Button type="button" variant="ghost" onClick={onRestart}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Escolher outro arquivo
        </Button>
        <Button type="button" variant="primary" onClick={submit} loading={analyze.isPending} disabled={!sheet}>
          <Sparkles className="h-4 w-4" aria-hidden="true" />
          Analisar{" "}
          {sheet && headerRow === sheet.header_row
            ? `${sheet.row_count} ${sheet.row_count === 1 ? "linha" : "linhas"}`
            : "planilha"}
        </Button>
      </div>
    </div>
  );
}
