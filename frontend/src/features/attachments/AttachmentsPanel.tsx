import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  Download,
  File as FileIcon,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Paperclip,
  RotateCcw,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { useCallback, useRef, useState, type DragEvent } from "react";

import { env } from "@/shared/config/env";
import { ApiError, apiRequest } from "@/shared/lib/api-client";
import { cn } from "@/shared/lib/cn";
import { uploadForm } from "@/shared/lib/upload";
import { Button, Skeleton, useToast } from "@/shared/ui";

export interface Attachment {
  id: string;
  file_name: string;
  content_type: string;
  extension: string | null;
  size_bytes: number;
  is_image: boolean;
  comment_id?: string | null;
  uploaded_by_name: string | null;
  created_at: string;
  can_delete: boolean;
}

type Owner = { kind: "task"; id: string } | { kind: "project"; id: string };

interface Upload {
  key: string;
  file: File;
  progress: number;
  state: "uploading" | "error";
  error?: string;
  cancel?: () => void;
}

const ACCEPT = ".png,.jpg,.jpeg,.gif,.webp,.heic,.heif,.pdf,.docx,.xlsx,.pptx,.txt,.csv";
const MAX_MB = 10;

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1).replace(".", ",")} MB`;
}

const basePath = (owner: Owner) => `/api/v1/${owner.kind === "task" ? "tasks" : "projects"}/${owner.id}/attachments`;
export const downloadUrl = (id: string, inline = false) =>
  `${env.apiUrl}/api/v1/attachments/${id}/download${inline ? "?inline=true" : ""}`;

function TypeIcon({ a }: { a: Attachment }) {
  const ext = (a.extension ?? "").toLowerCase();
  const Icon = a.is_image ? ImageIcon : ext === ".xlsx" || ext === ".csv" ? FileSpreadsheet : ext === ".pdf" || ext === ".docx" || ext === ".txt" ? FileText : FileIcon;
  return <Icon className="h-5 w-5 text-[var(--accent-primary)]" aria-hidden="true" />;
}

/** Attachments of a task or project: drag & drop, progress, retry/cancel, list, download, delete. */
export function AttachmentsPanel({ owner, canWrite }: { owner: Owner; canWrite: boolean }) {
  const { toast } = useToast();
  const qc = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploads, setUploads] = useState<Upload[]>([]);
  const key = ["attachments", owner.kind, owner.id] as const;

  const list = useQuery({ queryKey: key, queryFn: () => apiRequest<Attachment[]>(basePath(owner)) });

  const remove = useMutation({
    mutationFn: (id: string) => apiRequest<void>(`/api/v1/attachments/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: key });
      void qc.invalidateQueries({ queryKey: ["tasks"] });
      toast({ type: "success", title: "Anexo removido" });
    },
    onError: (err) => toast({ type: "error", title: "Não foi possível remover", description: err instanceof ApiError ? err.message : "" }),
  });

  const start = useCallback(
    (file: File, existingKey?: string) => {
      const k = existingKey ?? `${file.name}-${file.size}-${Date.now()}-${Math.random()}`;
      if (file.size > MAX_MB * 1024 * 1024) {
        setUploads((u) => [...u.filter((x) => x.key !== k), { key: k, file, progress: 0, state: "error", error: `Passa do limite de ${MAX_MB} MB.` }]);
        return;
      }
      const handle = uploadForm<Attachment>(
        basePath(owner),
        () => {
          const form = new FormData();
          form.append("file", file);
          return form;
        },
        (pct) => setUploads((u) => u.map((x) => (x.key === k ? { ...x, progress: pct } : x))),
      );
      setUploads((u) => [...u.filter((x) => x.key !== k), { key: k, file, progress: 0, state: "uploading", cancel: handle.cancel }]);
      handle.promise.then(
        () => {
          setUploads((u) => u.filter((x) => x.key !== k));
          void qc.invalidateQueries({ queryKey: key });
          void qc.invalidateQueries({ queryKey: ["tasks"] });
        },
        (err) => {
          if (err instanceof ApiError && err.code === "UPLOAD_CANCELLED") {
            setUploads((u) => u.filter((x) => x.key !== k));
            return;
          }
          setUploads((u) =>
            u.map((x) => (x.key === k ? { ...x, state: "error", error: err instanceof ApiError ? err.message : "Falha no envio." } : x)),
          );
        },
      );
    },
    [owner, qc, key],
  );

  const pick = (files: FileList | null) => {
    if (!files) return;
    Array.from(files).slice(0, 10).forEach((f) => start(f));
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (canWrite) pick(e.dataTransfer.files);
  };

  const items = list.data ?? [];

  return (
    <div className="space-y-4">
      {canWrite && (
        <div
          role="button"
          tabIndex={0}
          aria-label="Adicionar anexos: arraste arquivos ou pressione Enter para escolher"
          onClick={() => inputRef.current?.click()}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              inputRef.current?.click();
            }
          }}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={cn(
            "flex cursor-pointer flex-col items-center justify-center gap-1.5 rounded-[var(--radius-md)] border-2 border-dashed px-4 py-6 text-center transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ring)]",
            dragging ? "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)]" : "border-[var(--border-default)] hover:border-[var(--accent-primary)]",
          )}
        >
          <UploadCloud className="h-7 w-7 text-[var(--accent-primary)]" aria-hidden="true" />
          <p className="text-sm font-medium text-[var(--text-primary)]">Arraste arquivos aqui ou clique para escolher</p>
          <p className="text-xs text-[var(--text-muted)]">Imagens, PDF, Word, Excel, PowerPoint, TXT ou CSV · até {MAX_MB} MB</p>
          <input
            ref={inputRef}
            type="file"
            multiple
            accept={ACCEPT}
            className="hidden"
            data-testid="attachment-input"
            onChange={(e) => {
              pick(e.target.files);
              e.target.value = "";
            }}
          />
        </div>
      )}

      {uploads.length > 0 && (
        <ul className="space-y-2" aria-live="polite" aria-label="Envios em andamento">
          {uploads.map((u) => (
            <li key={u.key} className="rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2.5">
              <div className="flex items-center justify-between gap-3 text-sm">
                <span className="min-w-0 truncate font-medium text-[var(--text-primary)]">{u.file.name}</span>
                {u.state === "uploading" ? (
                  <span className="flex shrink-0 items-center gap-2">
                    <span className="font-mono text-xs tabular-nums text-[var(--text-secondary)]">{u.progress}%</span>
                    <button type="button" onClick={() => u.cancel?.()} aria-label={`Cancelar envio de ${u.file.name}`} className="rounded p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer">
                      <X className="h-4 w-4" />
                    </button>
                  </span>
                ) : (
                  <span className="flex shrink-0 items-center gap-1">
                    <Button type="button" size="sm" variant="ghost" onClick={() => start(u.file, u.key)}>
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      Tentar de novo
                    </Button>
                    <button type="button" onClick={() => setUploads((x) => x.filter((y) => y.key !== u.key))} aria-label="Descartar" className="rounded p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer">
                      <X className="h-4 w-4" />
                    </button>
                  </span>
                )}
              </div>
              {u.state === "uploading" ? (
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[var(--bg-surface-muted)]" role="progressbar" aria-valuenow={u.progress} aria-valuemin={0} aria-valuemax={100} aria-label={`Enviando ${u.file.name}`}>
                  <div className="h-full rounded-full bg-[var(--accent-primary)] transition-[width] duration-200" style={{ width: `${u.progress}%` }} />
                </div>
              ) : (
                <p className="mt-1 flex items-center gap-1.5 text-xs text-[var(--state-overdue-fg)]" role="alert">
                  <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
                  {u.error}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}

      {list.isLoading ? (
        <div className="space-y-2">
          <Skeleton className="h-14" />
          <Skeleton className="h-14" />
        </div>
      ) : list.isError ? (
        <div className="flex items-center justify-between gap-3 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] px-3 py-3 text-sm text-[var(--text-secondary)]">
          Não foi possível carregar os anexos.
          <Button type="button" size="sm" variant="secondary" onClick={() => void list.refetch()}>
            Tentar de novo
          </Button>
        </div>
      ) : items.length === 0 && uploads.length === 0 ? (
        <p className="flex items-center justify-center gap-2 py-4 text-sm text-[var(--text-muted)]">
          <Paperclip className="h-4 w-4" aria-hidden="true" />
          Nenhum anexo ainda.{canWrite ? " Arraste fotos, PDFs ou documentos para cá." : ""}
        </p>
      ) : (
        <ul className="space-y-2" aria-label="Anexos">
          {items.map((a) => (
            <li key={a.id} className="flex items-center gap-3 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5">
              <a
                href={downloadUrl(a.id, true)}
                target="_blank"
                rel="noopener noreferrer"
                className="flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-[var(--radius-xs)] bg-[var(--bg-surface-muted)]"
                aria-label={`Abrir ${a.file_name}`}
              >
                {a.is_image && a.extension !== ".heic" && a.extension !== ".heif" ? (
                  <img src={downloadUrl(a.id, true)} alt="" loading="lazy" className="h-full w-full object-cover" />
                ) : (
                  <TypeIcon a={a} />
                )}
              </a>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-[var(--text-primary)]" title={a.file_name}>
                  {a.file_name}
                </p>
                <p className="truncate text-xs text-[var(--text-muted)]">
                  {formatBytes(a.size_bytes)} · {a.uploaded_by_name ?? "—"} · {new Date(a.created_at).toLocaleDateString("pt-BR")}
                </p>
              </div>
              <a
                href={downloadUrl(a.id)}
                download={a.file_name}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[var(--radius-sm)] text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]"
                aria-label={`Baixar ${a.file_name}`}
              >
                <Download className="h-4 w-4" />
              </a>
              {a.can_delete && canWrite && (
                <button
                  type="button"
                  onClick={() => window.confirm(`Remover "${a.file_name}"?`) && remove.mutate(a.id)}
                  aria-label={`Remover ${a.file_name}`}
                  className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[var(--radius-sm)] text-[var(--text-muted)] hover:bg-[var(--state-overdue-bg)] hover:text-[var(--state-overdue-fg)] cursor-pointer"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
