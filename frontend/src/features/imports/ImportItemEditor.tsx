import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import type { LabelItem, OrganizationMember, ProjectItem, TaskPriority, TaskStatus } from "@/features/tasks/types";
import { cn } from "@/shared/lib/cn";
import { Button } from "@/shared/ui";

import { formatFullDate, PRIORITY_LABELS, STATUS_LABELS } from "./logic";
import type { ImportItem, ImportItemData } from "./types";
import { Field, fieldClass, SourceBadge } from "./ui";

export interface ImportItemEditorProps {
  item: ImportItem;
  allItems: ImportItem[];
  members: OrganizationMember[];
  projects: ProjectItem[];
  labels: LabelItem[];
  saving: boolean;
  onSave: (data: ImportItemData) => void;
  onCancel: () => void;
}

export function ImportItemEditor({ item, allItems, members, projects, labels, saving, onSave, onCancel }: ImportItemEditorProps) {
  const [draft, setDraft] = useState<ImportItemData>(() => ({ ...item.data, checklist: [...item.data.checklist] }));
  const [newCheck, setNewCheck] = useState("");
  const id = (f: string) => `edit-${item.id}-${f}`;
  const set = <K extends keyof ImportItemData>(key: K, value: ImportItemData[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const titleError = !draft.title || draft.title.trim().length < 2;
  const others = allItems.filter((o) => o.position !== item.position && o.data.title);

  return (
    <form
      className="space-y-4 border-t border-[var(--border-subtle)] pt-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (titleError) return;
        onSave({ ...draft, title: draft.title?.trim() ?? null, description: draft.description?.trim() || null });
      }}
      aria-label={`Editar ${item.data.title ?? "tarefa"}`}
    >
      <Field label="Título *" htmlFor={id("title")}>
        <input
          id={id("title")}
          className={cn(fieldClass, titleError && "border-[var(--state-today-fg)]")}
          value={draft.title ?? ""}
          maxLength={255}
          aria-invalid={titleError}
          onChange={(e) => set("title", e.target.value)}
          autoFocus
        />
        {titleError && <span className="text-xs text-[var(--state-today-fg)]">Informe um título (mínimo 2 caracteres).</span>}
      </Field>

      <Field label="Descrição" htmlFor={id("desc")}>
        <textarea
          id={id("desc")}
          rows={2}
          className={cn(fieldClass, "py-2")}
          value={draft.description ?? ""}
          maxLength={5000}
          onChange={(e) => set("description", e.target.value)}
        />
      </Field>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Field label="Projeto" htmlFor={id("project")} hint={item.mentions.project_mention ? `Mencionado: "${item.mentions.project_mention}"` : undefined}>
          <select id={id("project")} className={fieldClass} value={draft.project_id ?? ""} onChange={(e) => set("project_id", e.target.value || null)}>
            <option value="">Sem projeto</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Responsável" htmlFor={id("assignee")} hint={item.mentions.assignee_mention ? `Mencionado: "${item.mentions.assignee_mention}"` : undefined}>
          <select id={id("assignee")} className={fieldClass} value={draft.assignee_id ?? ""} onChange={(e) => set("assignee_id", e.target.value || null)}>
            <option value="">Sem responsável</option>
            {members.map((m) => (
              <option key={m.user_id} value={m.user_id}>
                {m.full_name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Prioridade" htmlFor={id("priority")}>
          <select id={id("priority")} className={fieldClass} value={draft.priority} onChange={(e) => set("priority", e.target.value as TaskPriority)}>
            {(Object.keys(PRIORITY_LABELS) as TaskPriority[]).map((p) => (
              <option key={p} value={p}>
                {PRIORITY_LABELS[p]}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Status" htmlFor={id("status")}>
          <select id={id("status")} className={fieldClass} value={draft.status} onChange={(e) => set("status", e.target.value as TaskStatus)}>
            {(Object.keys(STATUS_LABELS) as TaskStatus[]).map((s) => (
              <option key={s} value={s}>
                {STATUS_LABELS[s]}
              </option>
            ))}
          </select>
        </Field>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Field label="Início" htmlFor={id("start")}>
          <input id={id("start")} type="date" className={fieldClass} value={draft.start_date ?? ""} onChange={(e) => set("start_date", e.target.value || null)} />
        </Field>
        <Field label="Hora de início" htmlFor={id("start-time")}>
          <input
            id={id("start-time")}
            type="time"
            className={fieldClass}
            value={draft.start_time?.slice(0, 5) ?? ""}
            disabled={!draft.start_date}
            onChange={(e) => set("start_time", e.target.value ? `${e.target.value}:00` : null)}
          />
        </Field>
        <Field label="Vencimento" htmlFor={id("due")}>
          <input id={id("due")} type="date" className={fieldClass} value={draft.due_date ?? ""} onChange={(e) => set("due_date", e.target.value || null)} />
        </Field>
        <Field label="Horário" htmlFor={id("due-time")} hint={draft.due_date && !draft.due_time ? "Sem horário: vence no fim do dia" : undefined}>
          <input
            id={id("due-time")}
            type="time"
            className={fieldClass}
            value={draft.due_time?.slice(0, 5) ?? ""}
            disabled={!draft.due_date}
            onChange={(e) => set("due_time", e.target.value ? `${e.target.value}:00` : null)}
          />
        </Field>
      </div>
      {draft.due_date && (
        <p className="-mt-2 flex flex-wrap items-center gap-2 text-xs text-[var(--text-secondary)]">
          Vence em <strong className="text-[var(--text-primary)]">{formatFullDate(draft.due_date)}</strong>
          {draft.due_date === item.data.due_date && <SourceBadge provenance={item.provenance.due_date} />}
        </p>
      )}

      <fieldset>
        <legend className="text-xs font-medium text-[var(--text-secondary)]">Checklist</legend>
        <ul className="mt-2 space-y-1.5">
          {draft.checklist.map((c, i) => (
            <li key={`${i}-${c}`} className="flex items-center gap-2">
              <input
                aria-label={`Item ${i + 1} do checklist`}
                className={cn(fieldClass, "min-h-10")}
                value={c}
                maxLength={255}
                onChange={(e) => set("checklist", draft.checklist.map((x, j) => (j === i ? e.target.value : x)))}
              />
              <button
                type="button"
                aria-label={`Remover item ${i + 1} do checklist`}
                onClick={() => set("checklist", draft.checklist.filter((_, j) => j !== i))}
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[var(--radius-sm)] text-[var(--text-muted)] hover:bg-[var(--state-today-bg)] hover:text-[var(--state-today-fg)] cursor-pointer"
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
        <div className="mt-2 flex gap-2">
          <input
            aria-label="Novo item do checklist"
            placeholder="Adicionar item"
            className={cn(fieldClass, "min-h-10")}
            value={newCheck}
            maxLength={255}
            onChange={(e) => setNewCheck(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && newCheck.trim()) {
                e.preventDefault();
                set("checklist", [...draft.checklist, newCheck.trim()]);
                setNewCheck("");
              }
            }}
          />
          <Button
            type="button"
            variant="secondary"
            size="sm"
            className="min-h-10"
            disabled={!newCheck.trim() || draft.checklist.length >= 50}
            onClick={() => {
              set("checklist", [...draft.checklist, newCheck.trim()]);
              setNewCheck("");
            }}
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span className="sr-only sm:not-sr-only">Adicionar</span>
          </Button>
        </div>
      </fieldset>

      {labels.length > 0 && (
        <fieldset>
          <legend className="text-xs font-medium text-[var(--text-secondary)]">Etiquetas</legend>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {labels.map((l) => {
              const on = draft.label_ids.includes(l.id);
              return (
                <button
                  key={l.id}
                  type="button"
                  aria-pressed={on}
                  onClick={() => set("label_ids", on ? draft.label_ids.filter((x) => x !== l.id) : [...draft.label_ids, l.id])}
                  className={cn(
                    "min-h-9 rounded-[var(--radius-full)] border px-3 text-xs font-medium cursor-pointer",
                    on ? "border-transparent text-white" : "border-[var(--border-default)] text-[var(--text-secondary)]",
                  )}
                  style={on ? { backgroundColor: l.color } : undefined}
                >
                  {l.name}
                </button>
              );
            })}
          </div>
        </fieldset>
      )}

      {others.length > 0 && (
        <fieldset>
          <legend className="text-xs font-medium text-[var(--text-secondary)]">Depende de (nesta importação)</legend>
          <div className="mt-2 max-h-40 space-y-1 overflow-y-auto">
            {others.map((o) => {
              const on = draft.depends_on.includes(o.position);
              const suggested = item.mentions.dependency_candidates.some((d) => d.position === o.position);
              return (
                <label key={o.id} className="flex min-h-10 cursor-pointer items-center gap-2 rounded-[var(--radius-sm)] px-2 text-sm hover:bg-[var(--bg-surface-hover)]">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-[var(--accent-primary)]"
                    checked={on}
                    onChange={() => set("depends_on", on ? draft.depends_on.filter((p) => p !== o.position) : [...draft.depends_on, o.position])}
                  />
                  <span className="min-w-0 flex-1 truncate">{o.data.title}</span>
                  {suggested && <span className="text-[10px] font-semibold uppercase text-[var(--state-upcoming-fg)]">sugerida</span>}
                </label>
              );
            })}
          </div>
        </fieldset>
      )}

      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button type="button" variant="secondary" onClick={onCancel} disabled={saving}>
          Cancelar
        </Button>
        <Button type="submit" variant="primary" loading={saving} disabled={titleError}>
          Salvar alterações
        </Button>
      </div>
    </form>
  );
}
