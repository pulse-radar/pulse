import { FileSpreadsheet, FileText, FileType2, FolderKanban, FolderPlus, History, Lock, ShieldCheck, Sparkles, Type, UploadCloud, X } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { Link } from "react-router-dom";

import { useCreateProject, useProjects } from "@/features/tasks/api";
import { cn } from "@/shared/lib/cn";
import { Button, Card } from "@/shared/ui";

import { uploadImportFile, useCreateTextImport, useImportHistory } from "./api";
import { formatBytes, precheckFile, STATUS_COPY } from "./logic";
import { CAPTURE_SOURCE_LABEL, type ImportCapabilities, type ImportJob } from "./types";
import { fieldClass } from "./ui";

type Mode = "XLSX" | "CSV" | "PDF" | "TEXT";

const OPTIONS: { mode: Mode; title: string; description: string; icon: typeof FileText; accept?: string }[] = [
  { mode: "XLSX", title: "Planilha XLSX", description: "Escolha a aba e mapeie as colunas", icon: FileSpreadsheet, accept: ".xlsx" },
  { mode: "CSV", title: "Arquivo CSV", description: "Separador e acentos detectados", icon: FileType2, accept: ".csv" },
  { mode: "PDF", title: "PDF", description: "Somente PDF com texto selecionável", icon: FileText, accept: ".pdf" },
  { mode: "TEXT", title: "Colar texto", description: "E-mails, atas, listas, anotações", icon: Type },
];

const EXAMPLE =
  "Entregar relatório até 20/11. João é responsável. Revisar contrato até 22/11. Preparar reunião para sexta-feira.";

export interface ImportUploadStepProps {
  capabilities?: ImportCapabilities;
  initialProjectId?: string | null;
  onCreated: (job: ImportJob) => void;
}

export function ImportUploadStep({ capabilities, initialProjectId, onCreated }: ImportUploadStepProps) {
  const projects = useProjects();
  const createProject = useCreateProject();
  const [newProjectName, setNewProjectName] = useState<string | null>(null);
  const history = useImportHistory();
  const createText = useCreateTextImport();
  const inputRef = useRef<HTMLInputElement>(null);

  const [mode, setMode] = useState<Mode>("XLSX");
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState("");
  const [projectId, setProjectId] = useState<string>(initialProjectId ?? "");
  const [dragging, setDragging] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const maxMb = capabilities?.max_file_mb ?? 10;
  const maxChars = capabilities?.max_text_chars ?? 50000;
  const busy = progress !== null || createText.isPending;
  const accept = OPTIONS.find((o) => o.mode === mode)?.accept;

  const pickFile = (f: File | null) => {
    setError(null);
    if (!f) return;
    const problem = precheckFile(f, maxMb);
    if (problem) {
      setFile(null);
      setError(problem);
      return;
    }
    const ext = f.name.toLowerCase().split(".").pop()?.toUpperCase() as Mode | undefined;
    if (ext && ext !== mode && (ext === "XLSX" || ext === "CSV" || ext === "PDF")) setMode(ext);
    setFile(f);
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    pickFile(e.dataTransfer.files?.[0] ?? null);
  };

  const addProject = () => {
    const name = (newProjectName ?? "").trim();
    if (name.length < 2) return;
    createProject.mutate(
      { name },
      {
        onSuccess: (p) => {
          setProjectId(p.id);
          setNewProjectName(null);
        },
        onError: (e) => setError(e instanceof Error ? e.message : "Não foi possível criar o projeto."),
      },
    );
  };

  const submit = async () => {
    if (busy) return;
    setError(null);
    if (!projectId) {
      setError("Escolha (ou crie) o projeto que vai receber as tarefas.");
      return;
    }
    if (mode === "TEXT") {
      if (text.trim().length < 3) {
        setError("Cole ou digite o texto que deseja transformar em tarefas.");
        return;
      }
      createText.mutate(
        { text, default_project_id: projectId || null },
        { onSuccess: onCreated, onError: (e) => setError(e instanceof Error ? e.message : "Falha ao enviar o texto.") },
      );
      return;
    }
    if (!file) {
      setError("Selecione um arquivo para continuar.");
      return;
    }
    try {
      setProgress(0);
      const job = await uploadImportFile(file, projectId || null, setProgress);
      onCreated(job);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível enviar o arquivo.");
    } finally {
      setProgress(null);
    }
  };

  const recent = (history.data?.items ?? []).filter((j) => !["COMPLETED", "CANCELLED"].includes(j.status)).slice(0, 4);

  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
      <Card className="space-y-5 p-4 sm:p-6">
        <div>
          <h2 className="font-[var(--font-display)] text-lg font-bold text-[var(--text-primary)]">
            Importar tarefas
          </h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            O PULSE analisa o conteúdo e mostra uma <strong>prévia editável</strong>. Nenhuma tarefa é criada
            antes da sua confirmação.
          </p>
        </div>

        <section
          aria-labelledby="import-project-title"
          className={cn(
            "rounded-[var(--radius-md)] border p-4",
            projectId ? "border-[var(--border-subtle)] bg-[var(--bg-surface)]" : "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)]",
          )}
        >
          <h3 id="import-project-title" className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <FolderKanban className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
            1. Em qual projeto as tarefas vão entrar?
          </h3>
          {newProjectName === null ? (
            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <label htmlFor="import-project" className="sr-only">
                Projeto de destino
              </label>
              <select
                id="import-project"
                value={projectId}
                onChange={(e) => setProjectId(e.target.value)}
                className={cn(fieldClass, "flex-1")}
                disabled={busy}
              >
                <option value="">Selecione o projeto…</option>
                {projects.data?.items.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              <Button type="button" variant="secondary" onClick={() => setNewProjectName("")} disabled={busy}>
                <FolderPlus className="h-4 w-4" aria-hidden="true" />
                Novo projeto
              </Button>
            </div>
          ) : (
            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <label htmlFor="import-new-project" className="sr-only">
                Nome do novo projeto
              </label>
              <input
                id="import-new-project"
                autoFocus
                value={newProjectName}
                onChange={(e) => setNewProjectName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addProject();
                  }
                }}
                placeholder="Nome do projeto, ex.: Abertura da loja Centro"
                className={cn(fieldClass, "flex-1")}
              />
              <Button type="button" onClick={addProject} loading={createProject.isPending} disabled={(newProjectName ?? "").trim().length < 2}>
                Criar projeto
              </Button>
              <Button type="button" variant="ghost" onClick={() => setNewProjectName(null)}>
                Cancelar
              </Button>
            </div>
          )}
        </section>

        <h3 className="-mb-2 text-sm font-semibold text-[var(--text-primary)]">2. De onde vêm as tarefas?</h3>
        <div role="radiogroup" aria-label="Tipo de conteúdo" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {OPTIONS.map(({ mode: m, title, description, icon: Icon }) => (
            <button
              key={m}
              type="button"
              role="radio"
              aria-checked={mode === m}
              onClick={() => {
                setMode(m);
                setError(null);
                if (m === "TEXT") setFile(null);
              }}
              className={cn(
                "flex min-h-24 flex-col items-start gap-1.5 rounded-[var(--radius-md)] border p-3 text-left transition-colors cursor-pointer",
                mode === m
                  ? "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)]"
                  : "border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-default)] hover:bg-[var(--bg-surface-hover)]",
              )}
            >
              <Icon className={cn("h-5 w-5", mode === m ? "text-[var(--accent-primary)]" : "text-[var(--text-secondary)]")} aria-hidden="true" />
              <span className="text-sm font-semibold text-[var(--text-primary)]">{title}</span>
              <span className="text-[11px] leading-snug text-[var(--text-muted)]">{description}</span>
            </button>
          ))}
        </div>

        {mode === "TEXT" ? (
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <label htmlFor="import-text" className="text-xs font-medium text-[var(--text-secondary)]">
                Texto para analisar
              </label>
              <button
                type="button"
                onClick={() => setText(EXAMPLE)}
                className="text-xs font-medium text-[var(--accent-primary)] hover:underline cursor-pointer"
              >
                Usar exemplo
              </button>
            </div>
            <textarea
              id="import-text"
              rows={8}
              value={text}
              maxLength={maxChars}
              onChange={(e) => setText(e.target.value)}
              placeholder={EXAMPLE}
              className={cn(fieldClass, "min-h-44 py-2.5 leading-relaxed")}
            />
            <p className="text-right text-[11px] tabular-nums text-[var(--text-muted)]">
              {text.length.toLocaleString("pt-BR")} / {maxChars.toLocaleString("pt-BR")}
            </p>
          </div>
        ) : (
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            className={cn(
              "relative flex flex-col items-center justify-center rounded-[var(--radius-lg)] border-2 border-dashed px-4 py-8 text-center transition-colors",
              dragging
                ? "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)]"
                : "border-[var(--border-default)] bg-[var(--bg-surface-muted)]/40",
            )}
          >
            {file ? (
              <div className="flex w-full max-w-md items-center gap-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 text-left">
                <FileText className="h-8 w-8 shrink-0 text-[var(--accent-primary)]" aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold text-[var(--text-primary)]">{file.name}</p>
                  <p className="text-xs text-[var(--text-muted)]">{formatBytes(file.size)}</p>
                </div>
                {!busy && (
                  <button
                    type="button"
                    onClick={() => setFile(null)}
                    aria-label="Remover arquivo"
                    className="flex h-9 w-9 items-center justify-center rounded-[var(--radius-sm)] text-[var(--text-muted)] hover:bg-[var(--bg-surface-hover)] cursor-pointer"
                  >
                    <X className="h-4 w-4" aria-hidden="true" />
                  </button>
                )}
              </div>
            ) : (
              <>
                <div className="flex h-12 w-12 items-center justify-center rounded-full bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]">
                  <UploadCloud className="h-6 w-6" aria-hidden="true" />
                </div>
                <p className="mt-3 text-sm font-semibold text-[var(--text-primary)]">
                  <span className="hidden sm:inline">Arraste o arquivo aqui ou </span>
                  <span className="sm:hidden">Toque para </span>
                  <span className="sm:lowercase">selecionar</span>
                </p>
                <p className="mt-1 text-xs text-[var(--text-muted)]">
                  XLSX, CSV ou PDF com texto · até {maxMb} MB
                </p>
              </>
            )}
            <input
              ref={inputRef}
              type="file"
              accept={accept ?? ".xlsx,.csv,.pdf"}
              className="sr-only"
              aria-label="Selecionar arquivo para importar"
              data-testid="import-file-input"
              onChange={(e) => {
                pickFile(e.target.files?.[0] ?? null);
                e.target.value = "";
              }}
            />
            {!file && (
              <Button type="button" variant="secondary" size="sm" className="mt-4" onClick={() => inputRef.current?.click()}>
                Selecionar arquivo
              </Button>
            )}
            {mode === "PDF" && !file && (
              <p className="mt-3 max-w-sm text-[11px] text-[var(--text-muted)]">
                PDFs digitalizados (imagem) ainda não são suportados — nesses casos, cole o texto.
              </p>
            )}
          </div>
        )}



        {progress !== null && (
          <div aria-live="polite">
            <div className="flex justify-between text-xs text-[var(--text-secondary)]">
              <span>Enviando arquivo…</span>
              <span className="tabular-nums">{progress}%</span>
            </div>
            <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-[var(--bg-surface-muted)]" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
              <div className="h-full rounded-full bg-[var(--accent-primary)] transition-all" style={{ width: `${progress}%` }} />
            </div>
          </div>
        )}

        {error && (
          <p role="alert" className="rounded-[var(--radius-sm)] bg-[var(--state-today-bg)] px-3 py-2 text-sm text-[var(--state-today-fg)]">
            {error}
          </p>
        )}

        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="primary" onClick={submit} loading={busy} className="w-full sm:w-auto">
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            Analisar conteúdo
          </Button>
        </div>
      </Card>

      <div className="space-y-4">
        <Card className="space-y-3 p-4">
          <h3 className="flex items-center gap-2 text-sm font-semibold tracking-normal text-[var(--text-primary)]">
            <ShieldCheck className="h-4 w-4 text-[var(--state-normal-fg)]" aria-hidden="true" />
            Como funciona
          </h3>
          <ol className="space-y-2 text-xs text-[var(--text-secondary)]">
            <li>1. Validamos o arquivo pelo conteúdo real, não só pela extensão.</li>
            <li>2. Extraímos o texto e identificamos tarefas, datas e pessoas.</li>
            <li>3. Você revisa, corrige e escolhe o que importar.</li>
            <li>4. Só então as tarefas são criadas, com lembretes automáticos.</li>
          </ol>
          <p className="flex items-start gap-2 rounded-[var(--radius-sm)] bg-[var(--bg-surface-muted)] p-2.5 text-[11px] text-[var(--text-secondary)]">
            <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            {capabilities?.uses_external_ai
              ? `Textos e PDFs são interpretados por IA externa (${capabilities.ai_provider}). Planilhas são processadas localmente.`
              : "A interpretação é feita localmente no PULSE — nenhum conteúdo é enviado a serviços externos."}{" "}
            Arquivos originais são apagados em até {capabilities?.retention.file_hours ?? 24}h.
          </p>
        </Card>

        {recent.length > 0 && (
          <Card className="p-4">
            <h3 className="flex items-center gap-2 text-sm font-semibold tracking-normal text-[var(--text-primary)]">
              <History className="h-4 w-4 text-[var(--text-muted)]" aria-hidden="true" />
              Continuar importação
            </h3>
            <ul className="mt-2 space-y-1">
              {recent.map((j) => (
                <li key={j.id}>
                  <Link
                    to={`/import/${j.id}`}
                    className="flex min-h-11 flex-col justify-center rounded-[var(--radius-sm)] px-2 py-1.5 hover:bg-[var(--bg-surface-hover)]"
                  >
                    <span className="truncate text-xs font-medium text-[var(--text-primary)]">
                      {CAPTURE_SOURCE_LABEL[j.source_type] ? `${CAPTURE_SOURCE_LABEL[j.source_type]} · ` : ""}
                      {j.original_filename ?? "Texto colado"}
                    </span>
                    <span className="text-[11px] text-[var(--text-muted)]">{STATUS_COPY[j.status]}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    </div>
  );
}
