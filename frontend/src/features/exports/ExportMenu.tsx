import { FileSpreadsheet, FileText } from "lucide-react";

import type { TaskFilters } from "@/features/tasks/api";
import { env } from "@/shared/config/env";

export type ExportFilters = Omit<TaskFilters, "limit" | "offset"> & { deadline_state?: string; title?: string };

export function exportQuery(filters: ExportFilters): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value === undefined || value === "" || value === false || value === null) continue;
    params.set(key, String(value));
  }
  return params.toString();
}

const btn =
  "inline-flex min-h-9 items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface-elevated)] px-3 text-xs font-medium text-[var(--text-primary)] shadow-[var(--shadow-xs)] hover:bg-[var(--bg-surface-hover)]";

/** "Excel" downloads the .xlsx from the API; "PDF" opens a print-ready report (Salvar como PDF). */
export function ExportButtons({ filters }: { filters: ExportFilters }) {
  const { title, ...apiFilters } = filters;
  const qs = exportQuery(apiFilters);
  const printQs = exportQuery(filters);
  return (
    <div className="flex items-center gap-2" role="group" aria-label="Exportar">
      <a href={`${env.apiUrl}/api/v1/exports/tasks.xlsx${qs ? `?${qs}` : ""}`} className={btn} title="Baixar planilha do Excel">
        <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
        Excel
      </a>
      <a href={`/print/tasks${printQs ? `?${printQs}` : ""}`} target="_blank" rel="noreferrer" className={btn} title={title ? `Relatório: ${title}` : "Relatório em PDF"}>
        <FileText className="h-4 w-4" aria-hidden="true" />
        PDF
      </a>
    </div>
  );
}
