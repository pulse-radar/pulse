import { AlertOctagon, ArrowLeft, Check, Loader2, RotateCcw, X } from "lucide-react";
import { motion } from "motion/react";

import { cn } from "@/shared/lib/cn";
import { Button, Card } from "@/shared/ui";

import { isTabular, STATUS_COPY } from "./logic";
import type { ImportJob } from "./types";

export interface ImportProgressProps {
  job: ImportJob;
  onReconfigure: () => void;
  onRestart: () => void;
  onCancel: () => void;
  cancelling?: boolean;
}

export function ImportProgress({ job, onReconfigure, onRestart, onCancel, cancelling }: ImportProgressProps) {
  if (job.status === "FAILED") {
    const canReconfigure = isTabular(job.source_type) && job.error_code !== "FILE_EXPIRED" && job.sheets.length > 0;
    return (
      <Card className="mx-auto max-w-xl p-6 text-center" role="alert">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-[var(--state-today-bg)] text-[var(--state-today-fg)]">
          <AlertOctagon className="h-6 w-6" aria-hidden="true" />
        </div>
        <h2 className="mt-4 font-[var(--font-display)] text-lg font-bold text-[var(--text-primary)]">
          {STATUS_COPY.FAILED}
        </h2>
        <p className="mt-2 text-sm text-[var(--text-secondary)]">
          {job.error_message ?? "Ocorreu um erro ao processar o conteúdo."}
        </p>
        <p className="mt-1 text-xs text-[var(--text-muted)]">Nenhuma tarefa foi criada.</p>
        <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-center">
          <Button type="button" variant="secondary" onClick={onRestart}>
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
            Nova importação
          </Button>
          {canReconfigure && (
            <Button type="button" variant="primary" onClick={onReconfigure}>
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              Ajustar configuração
            </Button>
          )}
        </div>
      </Card>
    );
  }

  const stages = [
    { label: "Arquivo validado", done: true },
    { label: isTabular(job.source_type) ? "Leitura da planilha" : "Extração do texto", done: job.status === "PROCESSING" && job.analyzed_at !== null },
    { label: "Identificação de tarefas, datas e pessoas", done: false },
    { label: "Validação e busca de duplicidades", done: false },
  ];
  const activeIdx = job.status === "UPLOADED" ? 1 : 2;

  return (
    <Card className="mx-auto max-w-xl p-6" aria-live="polite" aria-busy="true">
      <div className="flex items-center gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]">
          <Loader2 className="h-5 w-5 animate-spin motion-reduce:animate-none" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <h2 className="font-[var(--font-display)] text-lg font-bold text-[var(--text-primary)]">{STATUS_COPY[job.status]}</h2>
          <p className="truncate text-xs text-[var(--text-muted)]">{job.original_filename ?? "Texto colado"}</p>
        </div>
      </div>

      <div className="mt-5 h-1.5 overflow-hidden rounded-full bg-[var(--bg-surface-muted)]" role="progressbar" aria-label="Processando">
        <motion.div
          className="h-full w-1/3 rounded-full bg-[var(--accent-primary)]"
          animate={{ x: ["-100%", "300%"] }}
          transition={{ duration: 1.4, repeat: Infinity, ease: "easeInOut" }}
        />
      </div>

      <ol className="mt-5 space-y-2.5">
        {stages.map((s, i) => {
          const done = s.done || i < activeIdx;
          const active = i === activeIdx;
          return (
            <li key={s.label} className="flex items-center gap-2.5 text-sm">
              <span
                className={cn(
                  "flex h-5 w-5 items-center justify-center rounded-full",
                  done ? "bg-[var(--state-normal-bg)] text-[var(--state-normal-fg)]" : "bg-[var(--bg-surface-muted)] text-[var(--text-muted)]",
                )}
              >
                {done ? <Check className="h-3 w-3" aria-hidden="true" /> : active ? <Loader2 className="h-3 w-3 animate-spin motion-reduce:animate-none" aria-hidden="true" /> : null}
              </span>
              <span className={cn(done || active ? "text-[var(--text-primary)]" : "text-[var(--text-muted)]")}>{s.label}</span>
            </li>
          );
        })}
      </ol>

      {job.attempts > 1 && (
        <p className="mt-4 rounded-[var(--radius-sm)] bg-[var(--state-attention-bg)] px-3 py-2 text-xs text-[var(--state-attention-fg)]">
          Falha temporária na análise — nova tentativa automática ({job.attempts} de 3).
        </p>
      )}
      <p className="mt-4 text-xs text-[var(--text-muted)]">
        Você pode sair desta página: o progresso fica salvo e a prévia estará disponível ao voltar.
      </p>
      <div className="mt-4 flex justify-end">
        <Button type="button" variant="ghost" size="sm" onClick={onCancel} loading={cancelling}>
          <X className="h-4 w-4" aria-hidden="true" />
          Cancelar importação
        </Button>
      </div>
    </Card>
  );
}
