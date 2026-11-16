import { Paperclip, X } from "lucide-react";
import { useRef } from "react";

import { ApiError } from "@/shared/lib/api-client";
import { uploadForm } from "@/shared/lib/upload";

import { type Attachment, downloadUrl, formatBytes } from "./AttachmentsPanel";

const ACCEPT = ".png,.jpg,.jpeg,.gif,.webp,.heic,.heif,.pdf,.docx,.xlsx,.pptx,.txt,.csv";
const MAX_FILES = 5;
const MAX_BYTES = 10 * 1024 * 1024;

/** Uploads the files one by one, linked to the comment. Returns the names that failed (with reason). */
export async function uploadCommentFiles(taskId: string, commentId: string, files: File[]): Promise<string[]> {
  const failed: string[] = [];
  for (const file of files) {
    try {
      await uploadForm<Attachment>(`/api/v1/tasks/${taskId}/attachments`, () => {
        const form = new FormData();
        form.append("file", file);
        form.append("comment_id", commentId);
        return form;
      }, () => {}).promise;
    } catch (err) {
      failed.push(`${file.name}: ${err instanceof ApiError ? err.message : "falha no envio"}`);
    }
  }
  return failed;
}

/** Paperclip + chips of the files chosen for a new comment. */
export function CommentFilePicker({
  files,
  onChange,
  onReject,
  disabled,
}: {
  files: File[];
  onChange: (files: File[]) => void;
  onReject: (message: string) => void;
  disabled?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const add = (list: FileList | null) => {
    if (!list) return;
    const next = [...files];
    for (const f of Array.from(list)) {
      if (f.size > MAX_BYTES) onReject(`${f.name} passa do limite de 10 MB.`);
      else if (next.length >= MAX_FILES) onReject(`No máximo ${MAX_FILES} arquivos por comentário.`);
      else next.push(f);
    }
    onChange(next);
  };

  return (
    <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5">
      <input
        ref={inputRef}
        type="file"
        multiple
        accept={ACCEPT}
        className="sr-only"
        aria-label="Anexar arquivos ao comentário"
        onChange={(e) => {
          add(e.target.files);
          e.target.value = "";
        }}
      />
      <button
        type="button"
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
        className="inline-flex min-h-9 items-center gap-1.5 rounded-[var(--radius-sm)] px-2 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)] disabled:opacity-50 cursor-pointer"
      >
        <Paperclip className="h-4 w-4" aria-hidden="true" />
        Anexar
      </button>
      {files.map((f, i) => (
        <span
          key={`${f.name}-${i}`}
          className="inline-flex max-w-[12rem] items-center gap-1 rounded-full bg-[var(--bg-surface-muted)] py-1 pl-2.5 pr-1 text-[11px] text-[var(--text-secondary)]"
        >
          <span className="truncate">{f.name}</span>
          <button
            type="button"
            aria-label={`Remover ${f.name}`}
            onClick={() => onChange(files.filter((_, j) => j !== i))}
            className="flex h-5 w-5 items-center justify-center rounded-full hover:bg-[var(--bg-surface-hover)] cursor-pointer"
          >
            <X className="h-3 w-3" aria-hidden="true" />
          </button>
        </span>
      ))}
    </div>
  );
}

/** Files attached to one comment: image thumbnails and file links. */
export function CommentFiles({ attachments }: { attachments: Attachment[] }) {
  if (!attachments.length) return null;
  return (
    <ul className="mt-2 flex flex-wrap gap-2" aria-label="Anexos do comentário">
      {attachments.map((a) =>
        a.is_image ? (
          <li key={a.id}>
            <a
              href={downloadUrl(a.id, true)}
              target="_blank"
              rel="noreferrer"
              title={a.file_name}
              className="block h-20 w-20 overflow-hidden rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)]"
            >
              <img src={downloadUrl(a.id, true)} alt={a.file_name} loading="lazy" className="h-full w-full object-cover" />
            </a>
          </li>
        ) : (
          <li key={a.id}>
            <a
              href={downloadUrl(a.id)}
              className="inline-flex max-w-[16rem] items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] px-2.5 py-1.5 text-xs text-[var(--text-primary)] hover:bg-[var(--bg-surface-hover)]"
            >
              <Paperclip className="h-3.5 w-3.5 shrink-0 text-[var(--accent-primary)]" aria-hidden="true" />
              <span className="truncate">{a.file_name}</span>
              <span className="shrink-0 text-[var(--text-muted)]">{formatBytes(a.size_bytes)}</span>
            </a>
          </li>
        ),
      )}
    </ul>
  );
}
