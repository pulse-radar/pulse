import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, CalendarDays, CheckSquare, LayoutTemplate, Repeat } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { useOrganizationMembers } from "@/features/tasks/api";
import { ApiError, apiRequest } from "@/shared/lib/api-client";
import { cn } from "@/shared/lib/cn";
import { Button, Input, Skeleton, useToast } from "@/shared/ui";

export interface TemplateItem {
  title: string;
  description?: string | null;
  offset_days: number;
  priority: "LOW" | "MEDIUM" | "HIGH" | "URGENT";
  recurrence?: string | null;
  checklist: string[];
  required_checklist?: string[];
  labels?: string[];
  requires_approval?: boolean;
}

export type TemplateKind = "PROJECT" | "TASK";

export interface ProjectTemplate {
  id: string;
  kind?: TemplateKind;
  name: string;
  description: string | null;
  color: string;
  builtin: boolean;
  archived?: boolean;
  duration_days: number;
  items: TemplateItem[];
}

export const PRIORITY_LABEL = { LOW: "Baixa", MEDIUM: "Média", HIGH: "Alta", URGENT: "Urgente" } as const;
const KEY = ["project-templates"] as const;
const BASE = "/api/v1/project-templates";

/** Templates of one kind; archived ones only when asked (management screen). */
export function useTemplates(kind: TemplateKind = "PROJECT", includeArchived = false, enabled = true) {
  return useQuery({
    queryKey: [...KEY, kind, includeArchived],
    queryFn: () => {
      const qs = kind === "PROJECT" && !includeArchived ? "" : `?kind=${kind}${includeArchived ? "&include_archived=true" : ""}`;
      return apiRequest<ProjectTemplate[]>(`${BASE}${qs}`);
    },
    enabled,
  });
}

export function useProjectTemplates() {
  return useTemplates("PROJECT");
}

export function useSaveAsTemplate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { project_id: string; name?: string }) =>
      apiRequest<ProjectTemplate>(BASE, { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: KEY }),
  });
}

export function useSaveTaskAsTemplate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { task_id: string; name?: string }) =>
      apiRequest<ProjectTemplate>(`${BASE}/from-task`, { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: KEY }),
  });
}

export interface InstantiateTaskPayload {
  template_id: string;
  project_id?: string | null;
  assignee_id?: string | null;
  start_date?: string | null;
  title?: string | null;
  request_id?: string;
}

export function useInstantiateTaskTemplate() {
  return useMutation({
    mutationFn: (payload: InstantiateTaskPayload) =>
      apiRequest<{ task_id: string }>(`${BASE}/instantiate-task`, { method: "POST", body: JSON.stringify(payload) }),
  });
}

/** Edit / duplicate / archive / restore (custom templates; built-ins can only be duplicated). */
export function useTemplateActions() {
  const qc = useQueryClient();
  const done = () => void qc.invalidateQueries({ queryKey: KEY });
  return {
    update: useMutation({
      mutationFn: ({ id, ...payload }: { id: string; name?: string; description?: string | null }) =>
        apiRequest<ProjectTemplate>(`${BASE}/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(payload) }),
      onSuccess: done,
    }),
    duplicate: useMutation({
      mutationFn: (id: string) => apiRequest<ProjectTemplate>(`${BASE}/${encodeURIComponent(id)}/duplicate`, { method: "POST" }),
      onSuccess: done,
    }),
    archive: useMutation({
      mutationFn: ({ id, archived }: { id: string; archived: boolean }) =>
        apiRequest<ProjectTemplate>(`${BASE}/${encodeURIComponent(id)}/${archived ? "archive" : "unarchive"}`, { method: "POST" }),
      onSuccess: done,
    }),
  };
}

export const errorText = (err: unknown) => (err instanceof ApiError ? err.message : "Tente novamente.");
const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

/** "Novo projeto a partir de um modelo": pick a template, see the tasks, choose name and start date. */
export function TemplateProjectForm({ onCancel }: { onCancel: () => void }) {
  const navigate = useNavigate();
  const { toast } = useToast();
  const qc = useQueryClient();
  const templates = useProjectTemplates();
  const members = useOrganizationMembers();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [start, setStart] = useState(today());
  const [assignee, setAssignee] = useState("");

  const selected = useMemo(() => templates.data?.find((t) => t.id === selectedId) ?? null, [templates.data, selectedId]);

  const create = useMutation({
    mutationFn: () =>
      apiRequest<{ project_id: string }>("/api/v1/project-templates/instantiate", {
        method: "POST",
        body: JSON.stringify({ template_id: selectedId, name: name.trim(), start_date: start, assignee_id: assignee || null }),
      }),
    onSuccess: ({ project_id }) => {
      void qc.invalidateQueries({ queryKey: ["projects"] });
      void qc.invalidateQueries({ queryKey: ["tasks"] });
      toast({ type: "success", title: "Projeto criado a partir do modelo", description: `${selected?.items.length ?? 0} tarefas prontas` });
      navigate(`/projects/${project_id}`);
    },
    onError: (err) => toast({ type: "error", title: "Não foi possível criar", description: errorText(err) }),
  });

  const remove = useMutation({
    mutationFn: (id: string) => apiRequest<void>(`/api/v1/project-templates/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setSelectedId(null);
      void qc.invalidateQueries({ queryKey: KEY });
    },
  });

  const dateFor = (offset: number) => {
    const [y, m, d] = start.split("-").map(Number);
    const dt = new Date(y, m - 1, d + offset);
    return dt.toLocaleDateString("pt-BR", { weekday: "short", day: "2-digit", month: "2-digit" }).replace(".", "");
  };

  if (templates.isLoading) return <Skeleton className="h-48" />;

  return (
    <div className="space-y-5">
      <div role="radiogroup" aria-label="Modelos de projeto" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {templates.data?.map((t) => {
          const on = t.id === selectedId;
          return (
            <button
              key={t.id}
              type="button"
              role="radio"
              aria-checked={on}
              onClick={() => {
                setSelectedId(t.id);
                if (!name.trim() || templates.data?.some((x) => x.name === name)) setName(t.name);
              }}
              className={cn(
                "relative overflow-hidden rounded-[var(--radius-md)] border p-4 text-left transition-colors cursor-pointer",
                on
                  ? "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)]"
                  : "border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-default)]",
              )}
            >
              <span aria-hidden="true" className="absolute inset-y-0 left-0 w-1" style={{ backgroundColor: t.color }} />
              <p className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
                <LayoutTemplate className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
                {t.name}
              </p>
              {t.description && <p className="mt-1 line-clamp-2 text-xs text-[var(--text-secondary)]">{t.description}</p>}
              <p className="mt-2 text-[11px] font-medium text-[var(--text-muted)]">
                {t.items.length} tarefas · {t.duration_days + 1} dias
                {!t.builtin && " · seu modelo"}
              </p>
            </button>
          );
        })}
      </div>

      {selected && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (name.trim().length >= 2 && start) create.mutate();
            }}
          >
            <Input label="Nome do projeto" value={name} onChange={(e) => setName(e.target.value)} />
            <Input label="Data de início" type="date" value={start} onChange={(e) => setStart(e.target.value)} />
            <div className="flex flex-col gap-1.5">
              <label htmlFor="tpl-assignee" className="text-xs font-medium text-[var(--text-secondary)]">
                Responsável pelas tarefas (opcional)
              </label>
              <select
                id="tpl-assignee"
                value={assignee}
                onChange={(e) => setAssignee(e.target.value)}
                className="min-h-11 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
              >
                <option value="">Definir depois</option>
                {members.data?.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {m.full_name}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-wrap justify-end gap-2 pt-2">
              {!selected.builtin && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="mr-auto"
                  loading={remove.isPending}
                  onClick={() => window.confirm(`Arquivar o modelo "${selected.name}"? Você pode restaurá-lo em Configurações.`) && remove.mutate(selected.id)}
                >
                  <Archive className="h-4 w-4" aria-hidden="true" />
                  Arquivar modelo
                </Button>
              )}
              <Button type="button" variant="ghost" size="sm" onClick={onCancel}>
                Cancelar
              </Button>
              <Button type="submit" size="sm" loading={create.isPending} disabled={name.trim().length < 2 || !start}>
                Criar projeto com {selected.items.length} tarefas
              </Button>
            </div>
          </form>

          <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-3">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">Tarefas que serão criadas</p>
            <ol className="space-y-1.5" aria-label="Tarefas do modelo">
              {selected.items.map((item, i) => (
                <li key={i} className="flex items-start justify-between gap-3 rounded-[var(--radius-sm)] bg-[var(--bg-surface)] px-3 py-2 text-sm">
                  <span className="min-w-0">
                    <span className="block truncate font-medium text-[var(--text-primary)]">{item.title}</span>
                    <span className="mt-0.5 flex flex-wrap items-center gap-x-3 text-[11px] text-[var(--text-muted)]">
                      <span>{PRIORITY_LABEL[item.priority]}</span>
                      {item.checklist.length > 0 && (
                        <span className="inline-flex items-center gap-1">
                          <CheckSquare className="h-3 w-3" aria-hidden="true" />
                          {item.checklist.length} itens
                        </span>
                      )}
                      {item.recurrence && (
                        <span className="inline-flex items-center gap-1">
                          <Repeat className="h-3 w-3" aria-hidden="true" />
                          repete
                        </span>
                      )}
                    </span>
                  </span>
                  <span className="inline-flex shrink-0 items-center gap-1 font-mono text-xs text-[var(--text-secondary)]">
                    <CalendarDays className="h-3.5 w-3.5" aria-hidden="true" />
                    {dateFor(item.offset_days)}
                  </span>
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}
    </div>
  );
}
