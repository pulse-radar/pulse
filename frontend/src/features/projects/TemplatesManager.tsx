import { Archive, ArchiveRestore, CheckSquare, Copy, LayoutTemplate, Pencil } from "lucide-react";
import { useState } from "react";

import { cn } from "@/shared/lib/cn";
import { Button, Card, Input, Skeleton, useToast } from "@/shared/ui";

import { errorText, type ProjectTemplate, type TemplateKind, useTemplateActions, useTemplates } from "./ProjectTemplates";

const KIND_TABS: [TemplateKind, string][] = [
  ["PROJECT", "Projetos"],
  ["TASK", "Tarefas"],
];

/** Settings card: every template of the workspace — edit, duplicate, archive, restore. */
export function TemplatesManagerCard() {
  const [kind, setKind] = useState<TemplateKind>("PROJECT");
  const [showArchived, setShowArchived] = useState(false);
  const templates = useTemplates(kind, showArchived);

  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-base font-bold">
            <LayoutTemplate className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
            Modelos
          </h2>
          <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
            Projetos e tarefas prontos para reutilizar. Os do PULSE podem ser duplicados e ajustados.
          </p>
        </div>
        <div role="tablist" aria-label="Tipo de modelo" className="inline-flex rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-1">
          {KIND_TABS.map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={kind === value}
              onClick={() => setKind(value)}
              className={cn(
                "min-h-9 rounded-[var(--radius-xs,4px)] px-3 text-xs font-semibold cursor-pointer",
                kind === value ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-sm" : "text-[var(--text-secondary)]",
              )}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <label className="mt-3 inline-flex min-h-9 items-center gap-2 text-xs text-[var(--text-secondary)] cursor-pointer">
        <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} className="h-4 w-4 accent-[var(--accent-primary)]" />
        Mostrar arquivados
      </label>

      <div className="mt-2 space-y-2">
        {templates.isLoading && <Skeleton className="h-24" />}
        {templates.isError && <p className="text-sm text-[var(--state-overdue-fg)]">Não foi possível carregar os modelos.</p>}
        {templates.data?.length === 0 && <p className="text-sm text-[var(--text-muted)]">Nenhum modelo por aqui.</p>}
        {templates.data?.map((t) => <TemplateRow key={t.id} template={t} />)}
      </div>
    </Card>
  );
}

function TemplateRow({ template: t }: { template: ProjectTemplate }) {
  const { toast } = useToast();
  const { update, duplicate, archive } = useTemplateActions();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(t.name);
  const [description, setDescription] = useState(t.description ?? "");
  const checklist = t.items.reduce((n, i) => n + i.checklist.length, 0);
  const fail = (title: string) => (err: unknown) => toast({ type: "error", title, description: errorText(err) });

  if (editing) {
    return (
      <form
        className="space-y-2 rounded-[var(--radius-md)] border border-[var(--accent-primary)] p-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (name.trim().length < 2) return;
          update.mutate(
            { id: t.id, name: name.trim(), description: description.trim() || null },
            {
              onSuccess: () => {
                setEditing(false);
                toast({ type: "success", title: "Modelo atualizado" });
              },
              onError: fail("Não foi possível salvar"),
            },
          );
        }}
      >
        <Input label="Nome do modelo" value={name} onChange={(e) => setName(e.target.value)} autoFocus />
        <Input label="Descrição" value={description} onChange={(e) => setDescription(e.target.value)} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(false)}>
            Cancelar
          </Button>
          <Button type="submit" size="sm" loading={update.isPending} disabled={name.trim().length < 2}>
            Salvar
          </Button>
        </div>
      </form>
    );
  }

  return (
    <div
      className={cn(
        "relative flex flex-wrap items-center gap-3 overflow-hidden rounded-[var(--radius-md)] border border-[var(--border-subtle)] py-2.5 pl-4 pr-2",
        t.archived && "opacity-60",
      )}
    >
      <span aria-hidden="true" className="absolute inset-y-0 left-0 w-1" style={{ backgroundColor: t.color }} />
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-semibold text-[var(--text-primary)]">
          {t.name}
          {t.builtin && <span className="ml-2 text-[11px] font-medium text-[var(--text-muted)]">PULSE</span>}
          {t.archived && <span className="ml-2 text-[11px] font-medium text-[var(--text-muted)]">arquivado</span>}
        </p>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-3 text-[11px] text-[var(--text-muted)]">
          {t.kind !== "TASK" && <span>{t.items.length} tarefas</span>}
          <span className="inline-flex items-center gap-1">
            <CheckSquare className="h-3 w-3" aria-hidden="true" />
            {checklist} itens de checklist
          </span>
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-1">
        {!t.builtin && !t.archived && (
          <Button type="button" variant="ghost" size="sm" aria-label={`Editar ${t.name}`} onClick={() => setEditing(true)}>
            <Pencil className="h-4 w-4" aria-hidden="true" />
          </Button>
        )}
        <Button
          type="button"
          variant="ghost"
          size="sm"
          aria-label={`Duplicar ${t.name}`}
          loading={duplicate.isPending}
          onClick={() =>
            duplicate.mutate(t.id, {
              onSuccess: (copy) => toast({ type: "success", title: "Modelo duplicado", description: copy.name }),
              onError: fail("Não foi possível duplicar"),
            })
          }
        >
          <Copy className="h-4 w-4" aria-hidden="true" />
        </Button>
        {!t.builtin && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            aria-label={t.archived ? `Restaurar ${t.name}` : `Arquivar ${t.name}`}
            loading={archive.isPending}
            onClick={() =>
              archive.mutate(
                { id: t.id, archived: !t.archived },
                {
                  onSuccess: () => toast({ type: "success", title: t.archived ? "Modelo restaurado" : "Modelo arquivado" }),
                  onError: fail("Não foi possível alterar"),
                },
              )
            }
          >
            {t.archived ? <ArchiveRestore className="h-4 w-4" aria-hidden="true" /> : <Archive className="h-4 w-4" aria-hidden="true" />}
          </Button>
        )}
      </div>
    </div>
  );
}
