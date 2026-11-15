import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  Copy,
  ExternalLink,
  Flag,
  FolderKanban,
  ListChecks,
  Pencil,
  Undo2,
  User,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";

import { useLabels, useOrganizationMembers, useProjects } from "@/features/tasks/api";
import { cn } from "@/shared/lib/cn";
import { Button, Card, EmptyState, useToast } from "@/shared/ui";

import { useBulkImportAction, useUpdateImportItem } from "./api";
import { ImportItemEditor } from "./ImportItemEditor";
import {
  filterItems,
  formatFullDate,
  formatShortDate,
  formatTime,
  itemSeverity,
  PRIORITY_LABELS,
  STATUS_LABELS,
  visibleWarnings,
  type ReviewFilter,
} from "./logic";
import type { ImportItem, ImportItemData, ImportItemsResponse, ImportJob, ItemUpdatePayload } from "./types";
import { fieldClass, SourceBadge, StatTile, WarningList } from "./ui";

export interface ImportPreviewProps {
  job: ImportJob;
  data: ImportItemsResponse;
  onContinue: () => void;
}

const FILTERS: { key: ReviewFilter; label: string }[] = [
  { key: "all", label: "Todas" },
  { key: "errors", label: "Com erros" },
  { key: "warnings", label: "Com avisos" },
  { key: "complete", label: "Completas" },
  { key: "unselected", label: "Removidas" },
];

export function ImportPreview({ job, data, onContinue }: ImportPreviewProps) {
  const { toast } = useToast();
  const update = useUpdateImportItem(job.id);
  const bulk = useBulkImportAction(job.id);
  const members = useOrganizationMembers();
  const projects = useProjects();
  const labels = useLabels();
  const [filter, setFilter] = useState<ReviewFilter>("all");
  const [editing, setEditing] = useState<string | null>(null);
  const [bulkProject, setBulkProject] = useState("");

  const { items, summary } = data;
  const shown = useMemo(() => filterItems(items, filter), [items, filter]);
  const projectName = useMemo(() => new Map((projects.data?.items ?? []).map((p) => [p.id, p.name])), [projects.data]);
  const memberName = useMemo(() => new Map((members.data ?? []).map((m) => [m.user_id, m.full_name])), [members.data]);
  const hasExactAssignees = items.some((i) => !i.data.assignee_id && i.mentions.assignee_candidates.filter((c) => c.match === "EXACT").length === 1);
  const hasExactProjects = items.some((i) => !i.data.project_id && i.mentions.project_candidates.filter((c) => c.match === "EXACT").length === 1);

  const patch = (item: ImportItem, payload: ItemUpdatePayload, success?: string) =>
    update.mutate(
      { itemId: item.id, payload },
      {
        onSuccess: () => {
          if (success) toast({ type: "success", title: success });
          setEditing(null);
        },
        onError: (e) => toast({ type: "error", title: "Não foi possível salvar", description: e instanceof Error ? e.message : undefined }),
      },
    );

  const runBulk = (action: Parameters<typeof bulk.mutate>[0], success: string) =>
    bulk.mutate(action, {
      onSuccess: () => toast({ type: "success", title: success }),
      onError: (e) => toast({ type: "error", title: "Ação não aplicada", description: e instanceof Error ? e.message : undefined }),
    });

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        <StatTile label="Identificadas" value={summary.total} />
        <StatTile label="Selecionadas" value={summary.selected} tone="accent" />
        <StatTile label="Completas" value={summary.complete} tone="ok" />
        <StatTile label="Com avisos" value={summary.with_warnings} tone="warn" />
        <StatTile label="Com erros" value={summary.with_errors} tone={summary.with_errors ? "danger" : "default"} />
      </div>

      {job.warnings.length > 0 && (
        <Card className="space-y-1 border-[var(--state-attention-border)] bg-[var(--state-attention-bg)] p-3">
          {job.warnings.map((w) => (
            <p key={w} className="flex items-start gap-2 text-xs text-[var(--state-attention-fg)]">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {w}
            </p>
          ))}
        </Card>
      )}

      <Card className="space-y-3 p-3 sm:p-4">
        <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1" role="tablist" aria-label="Filtrar itens">
          {FILTERS.map((f) => {
            const count = filterItems(items, f.key).length;
            return (
              <button
                key={f.key}
                type="button"
                role="tab"
                aria-selected={filter === f.key}
                onClick={() => setFilter(f.key)}
                className={cn(
                  "min-h-9 shrink-0 rounded-[var(--radius-full)] border px-3 text-xs font-medium transition-colors cursor-pointer",
                  filter === f.key
                    ? "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]"
                    : "border-[var(--border-subtle)] text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)]",
                )}
              >
                {f.label} <span className="tabular-nums opacity-70">{count}</span>
              </button>
            );
          })}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" size="sm" variant="secondary" disabled={bulk.isPending} onClick={() => runBulk({ action: "select_all" }, "Todas selecionadas")}>
            Selecionar todas
          </Button>
          <Button type="button" size="sm" variant="secondary" disabled={bulk.isPending} onClick={() => runBulk({ action: "select_valid" }, "Somente itens sem erros selecionados")}>
            Só as válidas
          </Button>
          <Button type="button" size="sm" variant="ghost" disabled={bulk.isPending} onClick={() => runBulk({ action: "deselect_all" }, "Seleção limpa")}>
            Limpar seleção
          </Button>
          {hasExactAssignees && (
            <Button type="button" size="sm" variant="secondary" disabled={bulk.isPending} onClick={() => runBulk({ action: "confirm_exact_assignees" }, "Responsáveis com correspondência exata confirmados")}>
              <User className="h-3.5 w-3.5" aria-hidden="true" />
              Confirmar responsáveis exatos
            </Button>
          )}
          {hasExactProjects && (
            <Button type="button" size="sm" variant="secondary" disabled={bulk.isPending} onClick={() => runBulk({ action: "confirm_exact_projects" }, "Projetos com correspondência exata confirmados")}>
              <FolderKanban className="h-3.5 w-3.5" aria-hidden="true" />
              Confirmar projetos exatos
            </Button>
          )}
          <div className="flex w-full items-center gap-2 sm:ml-auto sm:w-auto">
            <select aria-label="Projeto para todas as tarefas" className={cn(fieldClass, "min-h-9 sm:w-48")} value={bulkProject} onChange={(e) => setBulkProject(e.target.value)}>
              <option value="">Projeto para todas…</option>
              {projects.data?.items.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={!bulkProject || bulk.isPending}
              onClick={() => runBulk({ action: "set_project", project_id: bulkProject }, "Projeto aplicado a todas")}
            >
              Aplicar
            </Button>
          </div>
        </div>
      </Card>

      {shown.length === 0 ? (
        <EmptyState
          icon={<CheckCircle2 className="h-5 w-5" aria-hidden="true" />}
          title="Nada neste filtro"
          description="Nenhum item corresponde ao filtro selecionado."
          action={<Button size="sm" variant="secondary" onClick={() => setFilter("all")}>Ver todas</Button>}
        />
      ) : (
        <ul className="space-y-3">
          {shown.map((item) => (
            <ItemCard
              key={item.id}
              item={item}
              projectName={projectName}
              memberName={memberName}
              editing={editing === item.id}
              busy={update.isPending}
              onToggleEdit={() => setEditing((cur) => (cur === item.id ? null : item.id))}
              onPatch={(payload, msg) => patch(item, payload, msg)}
              editor={
                editing === item.id ? (
                  <ImportItemEditor
                    item={item}
                    allItems={items}
                    members={members.data ?? []}
                    projects={projects.data?.items ?? []}
                    labels={labels.data ?? []}
                    saving={update.isPending}
                    onCancel={() => setEditing(null)}
                    onSave={(d: ImportItemData) => patch(item, { data: d }, "Item atualizado")}
                  />
                ) : null
              }
            />
          ))}
        </ul>
      )}

      {/* Sticky action bar (stays above the mobile bottom navigation) */}
      <div className="sticky bottom-20 z-[var(--z-sticky)] rounded-[var(--radius-lg)] border border-[var(--border-default)] bg-[var(--bg-surface-elevated)]/95 px-4 py-3 shadow-[var(--shadow-md)] backdrop-blur-md md:bottom-4">
        <div className="flex items-center justify-between gap-3">
          <p className="min-w-0 text-xs text-[var(--text-secondary)]" aria-live="polite">
            <strong className="text-[var(--text-primary)]">{summary.selected}</strong> de {summary.total} selecionadas
            {summary.with_errors > 0 && (
              <span className="ml-2 text-[var(--state-today-fg)]">· {summary.with_errors} com pendências</span>
            )}
          </p>
          <Button type="button" variant="primary" disabled={!summary.can_confirm} onClick={onContinue}>
            Revisar e confirmar
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>
      </div>
    </div>
  );
}

interface ItemCardProps {
  item: ImportItem;
  projectName: Map<string, string>;
  memberName: Map<string, string>;
  editing: boolean;
  busy: boolean;
  onToggleEdit: () => void;
  onPatch: (payload: ItemUpdatePayload, successMessage?: string) => void;
  editor: React.ReactNode;
}

function ItemCard({ item, projectName, memberName, editing, busy, onToggleEdit, onPatch, editor }: ItemCardProps) {
  const [showSource, setShowSource] = useState(false);
  const sev = itemSeverity(item);
  const d = item.data;
  const dueProv = item.provenance.due_date;
  const ambiguousDue = dueProv?.source === "AMBIGUOUS";
  const warnings = visibleWarnings(item.warnings);
  const SevIcon = sev === "error" ? AlertCircle : sev === "warning" ? AlertTriangle : CheckCircle2;
  const titleId = `import-item-${item.id}`;

  const setData = (changes: Partial<ImportItemData>, msg: string) => onPatch({ data: { ...d, ...changes } }, msg);

  return (
    <li
      aria-labelledby={titleId}
      className={cn(
        "rounded-[var(--radius-lg)] border bg-[var(--bg-surface)] p-3 shadow-[var(--shadow-xs)] transition-opacity sm:p-4",
        sev === "error" && item.selected && "border-[var(--state-today-border)]",
        sev !== "error" && "border-[var(--border-subtle)]",
        !item.selected && "opacity-60",
      )}
    >
      <div className="flex items-start gap-3">
        <input
          type="checkbox"
          className="mt-1 h-5 w-5 shrink-0 cursor-pointer accent-[var(--accent-primary)]"
          checked={item.selected}
          disabled={busy}
          aria-label={`Importar "${d.title ?? "sem título"}"`}
          onChange={(e) => onPatch({ selected: e.target.checked })}
        />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <h3 id={titleId} className={cn("text-sm font-semibold leading-snug tracking-normal sm:text-base", d.title ? "text-[var(--text-primary)]" : "italic text-[var(--state-today-fg)]")}>
              {d.title ?? "Sem título"}
            </h3>
            <span
              className={cn(
                "flex shrink-0 items-center gap-1 text-[11px] font-medium",
                sev === "error" && "text-[var(--state-today-fg)]",
                sev === "warning" && "text-[var(--state-upcoming-fg)]",
                sev === "ok" && "text-[var(--state-normal-fg)]",
              )}
            >
              <SevIcon className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">{sev === "error" ? "Pendente" : sev === "warning" ? "Com avisos" : "Completa"}</span>
            </span>
          </div>

          <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-[var(--text-secondary)]">
            <div className="flex items-center gap-1.5">
              <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" />
              <dt className="sr-only">Vencimento</dt>
              <dd className="flex flex-wrap items-center gap-1.5">
                {d.due_date ? (
                  <span className="font-medium text-[var(--text-primary)]">
                    {formatFullDate(d.due_date)}
                    {d.due_time ? ` · ${formatTime(d.due_time)}` : ""}
                  </span>
                ) : (
                  <span>Sem prazo</span>
                )}
                <SourceBadge provenance={dueProv} />
              </dd>
            </div>
            <div className="flex items-center gap-1.5">
              <Flag className="h-3.5 w-3.5" aria-hidden="true" />
              <dt className="sr-only">Prioridade</dt>
              <dd className="flex items-center gap-1.5">
                {PRIORITY_LABELS[d.priority]} <SourceBadge provenance={item.provenance.priority} />
              </dd>
            </div>
            <div className="flex items-center gap-1.5">
              <dt className="sr-only">Status</dt>
              <dd className="flex items-center gap-1.5">
                {STATUS_LABELS[d.status]} <SourceBadge provenance={item.provenance.status} />
              </dd>
            </div>
            <div className="flex items-center gap-1.5">
              <User className="h-3.5 w-3.5" aria-hidden="true" />
              <dt className="sr-only">Responsável</dt>
              <dd>{d.assignee_id ? memberName.get(d.assignee_id) ?? "Responsável" : "Sem responsável"}</dd>
            </div>
            {d.project_id && (
              <div className="flex items-center gap-1.5">
                <FolderKanban className="h-3.5 w-3.5" aria-hidden="true" />
                <dt className="sr-only">Projeto</dt>
                <dd>{projectName.get(d.project_id) ?? "Projeto"}</dd>
              </div>
            )}
            {d.checklist.length > 0 && (
              <div className="flex items-center gap-1.5">
                <ListChecks className="h-3.5 w-3.5" aria-hidden="true" />
                <dt className="sr-only">Checklist</dt>
                <dd>{d.checklist.length} itens</dd>
              </div>
            )}
          </dl>

          {item.selected && warnings.length > 0 && (
            <div className="mt-3">
              <WarningList warnings={warnings} compact />
            </div>
          )}

          {/* Quick resolutions */}
          {item.selected && (
            <div className="mt-3 flex flex-wrap gap-2">
              {ambiguousDue && dueProv.alternatives.length > 0 &&
                dueProv.alternatives.map((alt) => (
                  <Button key={alt} type="button" size="sm" variant="secondary" disabled={busy} onClick={() => setData({ due_date: alt }, `Vencimento definido: ${formatShortDate(alt)}`)}>
                    Usar {formatShortDate(alt)}
                  </Button>
                ))}
              {ambiguousDue && d.due_date && dueProv.alternatives.length === 0 && (
                <Button type="button" size="sm" variant="secondary" disabled={busy} onClick={() => onPatch({ confirm_fields: ["due_date"] }, "Data confirmada")}>
                  Confirmar {formatShortDate(d.due_date)}
                </Button>
              )}
              {!d.assignee_id &&
                item.mentions.assignee_candidates.slice(0, 3).map((c) => (
                  <Button key={c.user_id} type="button" size="sm" variant="secondary" disabled={busy} onClick={() => setData({ assignee_id: c.user_id }, `Responsável: ${c.full_name}`)}>
                    <User className="h-3.5 w-3.5" aria-hidden="true" />
                    {c.full_name}
                    {c.match === "PARTIAL" && <span className="text-[10px] text-[var(--text-muted)]">(parcial)</span>}
                  </Button>
                ))}
              {!d.project_id &&
                item.mentions.project_candidates.slice(0, 2).map((c) => (
                  <Button key={c.id} type="button" size="sm" variant="secondary" disabled={busy} onClick={() => setData({ project_id: c.id }, `Projeto: ${c.name}`)}>
                    <FolderKanban className="h-3.5 w-3.5" aria-hidden="true" />
                    {c.name}
                  </Button>
                ))}
              {d.depends_on.length === 0 &&
                item.mentions.dependency_candidates.map((c) => (
                  <Button key={c.position} type="button" size="sm" variant="secondary" disabled={busy} onClick={() => setData({ depends_on: [c.position] }, "Dependência vinculada")}>
                    Depende de: {c.title}
                  </Button>
                ))}
            </div>
          )}

          {item.duplicates.length > 0 && item.selected && (
            <div className="mt-3 rounded-[var(--radius-md)] border border-[var(--state-upcoming-border)] bg-[var(--state-upcoming-bg)] p-3">
              <p className="flex items-center gap-1.5 text-xs font-semibold text-[var(--state-upcoming-fg)]">
                <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                Possível duplicidade
              </p>
              <ul className="mt-1.5 space-y-1 text-xs text-[var(--text-secondary)]">
                {item.duplicates.map((dup, i) => (
                  <li key={`${dup.task_id ?? dup.position}-${i}`} className="flex flex-wrap items-center gap-x-2">
                    <span className="font-medium text-[var(--text-primary)]">{dup.title}</span>
                    <span>{dup.reasons.join(" · ")}</span>
                    {dup.position !== null && <span>(item {dup.position + 1} deste arquivo)</span>}
                    {dup.task_id && (
                      <a
                        href={`/tasks?search=${encodeURIComponent(dup.title)}`}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 font-medium text-[var(--accent-primary)] hover:underline"
                      >
                        Revisar existente <ExternalLink className="h-3 w-3" aria-hidden="true" />
                      </a>
                    )}
                  </li>
                ))}
              </ul>
              <div className="mt-2.5 flex flex-wrap gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant={item.duplicate_decision === "IMPORT_ANYWAY" ? "primary" : "secondary"}
                  disabled={busy}
                  onClick={() => onPatch({ duplicate_decision: "IMPORT_ANYWAY" }, "Será importada mesmo assim")}
                >
                  Importar mesmo assim
                </Button>
                <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => onPatch({ duplicate_decision: "DISCARD" }, "Item descartado")}>
                  Descartar item
                </Button>
              </div>
            </div>
          )}

          <div className="mt-3 flex flex-wrap items-center gap-1">
            <Button type="button" size="sm" variant="ghost" onClick={onToggleEdit} aria-expanded={editing}>
              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
              {editing ? "Fechar edição" : "Editar"}
            </Button>
            {item.selected ? (
              <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => onPatch({ selected: false }, "Removida da importação")}>
                <X className="h-3.5 w-3.5" aria-hidden="true" />
                Remover
              </Button>
            ) : (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={() => onPatch(item.duplicate_decision === "DISCARD" ? { selected: true, clear_duplicate_decision: true } : { selected: true })}
              >
                <Undo2 className="h-3.5 w-3.5" aria-hidden="true" />
                Incluir novamente
              </Button>
            )}
            {(item.raw_excerpt || item.source_ref) && (
              <button
                type="button"
                onClick={() => setShowSource((s) => !s)}
                aria-expanded={showSource}
                className="ml-auto inline-flex min-h-9 items-center gap-1 rounded-[var(--radius-sm)] px-2 text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
              >
                {item.source_ref ?? "Origem"}
                <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", showSource && "rotate-180")} aria-hidden="true" />
              </button>
            )}
          </div>
          {showSource && item.raw_excerpt && (
            <blockquote className="mt-2 whitespace-pre-wrap break-words rounded-[var(--radius-sm)] border-l-2 border-[var(--border-strong)] bg-[var(--bg-surface-muted)] px-3 py-2 font-mono text-[11px] text-[var(--text-secondary)]">
              {item.raw_excerpt}
            </blockquote>
          )}
          {editor}
        </div>
      </div>
    </li>
  );
}
