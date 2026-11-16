import {
  CheckSquare,
  FileUp,
  LayoutGrid,
  List,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useOutletContext, useSearchParams } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { ExportButtons } from "@/features/exports/ExportMenu";
import {
  useLabels,
  useOrganizationMembers,
  useProjects,
  useTask,
  useTasks,
} from "@/features/tasks/api";
import { KanbanBoard } from "@/features/tasks/KanbanBoard";
import { TaskCard } from "@/features/tasks/TaskCard";
import { TaskDetailDrawer } from "@/features/tasks/TaskDetailDrawer";
import type { TaskItem, TaskPriority, TaskStatus } from "@/features/tasks/types";
import { Button, Card, EmptyState, Skeleton } from "@/shared/ui";

export function TasksPage() {
  const { organization } = useAuth();
  const canWrite = (organization?.role ?? "MEMBER") !== "VIEWER";
  const { openCreateTask } = useOutletContext<{ openCreateTask: () => void }>();
  const [searchParams, setSearchParams] = useSearchParams();

  const [viewMode, setViewMode] = useState<"kanban" | "list">("kanban");
  const [assignedToMe, setAssignedToMe] = useState(false);
  const [statusFilter, setStatusFilter] = useState<TaskStatus | "">("");
  const [priorityFilter, setPriorityFilter] = useState<TaskPriority | "">("");
  const [labelFilter, setLabelFilter] = useState("");
  const [assigneeFilter, setAssigneeFilter] = useState("");
  const [deadlineFilter, setDeadlineFilter] = useState("");
  const [search, setSearch] = useState(() => searchParams.get("search") ?? "");
  const [selectedTask, setSelectedTask] = useState<TaskItem | null>(null);

  // Opened from the global search (Ctrl+K): /tasks?task=<id>
  const linkedTaskId = searchParams.get("task");
  const linkedTask = useTask(linkedTaskId);
  useEffect(() => {
    if (linkedTask.data) {
      setSelectedTask(linkedTask.data);
      const next = new URLSearchParams(searchParams);
      next.delete("task");
      setSearchParams(next, { replace: true });
    }
  }, [linkedTask.data]); // eslint-disable-line react-hooks/exhaustive-deps

  const projectIdFilter = searchParams.get("project_id") ?? "";
  const projects = useProjects();
  const labels = useLabels();
  const members = useOrganizationMembers();

  const tasks = useTasks({
    assigned_to_me: assignedToMe,
    status: viewMode === "list" ? statusFilter : "",
    priority: priorityFilter,
    project_id: projectIdFilter || undefined,
    label_id: labelFilter || undefined,
    assignee_id: !assignedToMe && assigneeFilter ? assigneeFilter : undefined,
    search: search.trim() || undefined,
    limit: 200,
  });

  const filteredItems = useMemo(() => {
    const items = tasks.data?.items ?? [];
    if (!deadlineFilter) return items;
    return items.filter((t) => t.deadline_state === deadlineFilter);
  }, [tasks.data?.items, deadlineFilter]);

  const handleProjectFilter = (nextProjectId: string) => {
    if (nextProjectId) {
      setSearchParams({ project_id: nextProjectId });
    } else {
      setSearchParams({});
    }
  };

  const selectClass =
    "h-9 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--text-primary)] focus:border-[var(--border-focus)] focus:outline-none";

  return (
    <div className="space-y-5">
      <Card className="p-4">
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                size="sm"
                variant={!assignedToMe ? "primary" : "secondary"}
                onClick={() => setAssignedToMe(false)}
              >
                Todas
              </Button>
              <Button
                type="button"
                size="sm"
                variant={assignedToMe ? "primary" : "secondary"}
                onClick={() => setAssignedToMe(true)}
              >
                Minhas tarefas
              </Button>

              <div className="ml-1 inline-flex rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface-muted)] p-0.5">
                <button
                  type="button"
                  onClick={() => setViewMode("kanban")}
                  className={`inline-flex items-center gap-1.5 rounded-[var(--radius-xs)] px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                    viewMode === "kanban"
                      ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  <LayoutGrid className="h-3.5 w-3.5" aria-hidden="true" />
                  Kanban
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode("list")}
                  className={`inline-flex items-center gap-1.5 rounded-[var(--radius-xs)] px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                    viewMode === "list"
                      ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  <List className="h-3.5 w-3.5" aria-hidden="true" />
                  Lista
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
            <ExportButtons
              filters={{
                assigned_to_me: assignedToMe,
                status: viewMode === "list" ? statusFilter : "",
                priority: priorityFilter,
                project_id: projectIdFilter || undefined,
                label_id: labelFilter || undefined,
                assignee_id: !assignedToMe && assigneeFilter ? assigneeFilter : undefined,
                search: search.trim() || undefined,
                deadline_state: deadlineFilter || undefined,
                title: assignedToMe ? "Minhas tarefas" : "Tarefas",
              }}
            />
            {canWrite && (
              <div className="flex items-center gap-2">
                <Link
                  to={projectIdFilter ? `/import?project_id=${projectIdFilter}` : "/import"}
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface-elevated)] px-3 text-xs font-medium text-[var(--text-primary)] shadow-[var(--shadow-xs)] hover:bg-[var(--bg-surface-hover)]"
                >
                  <FileUp className="h-4 w-4" aria-hidden="true" />
                  Importar
                </Link>
                <Button type="button" size="sm" onClick={openCreateTask}>
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  Nova tarefa
                </Button>
              </div>
            )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative flex-1 min-w-[180px]">
              <Search
                className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
                aria-hidden="true"
              />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Buscar tarefas..."
                className="h-9 w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] pl-8 pr-3 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--border-focus)] focus:outline-none"
              />
            </div>

            <select
              value={projectIdFilter}
              onChange={(e) => handleProjectFilter(e.target.value)}
              aria-label="Filtrar por projeto"
              className={selectClass}
            >
              <option value="">Todos projetos</option>
              {projects.data?.items.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>

            {!assignedToMe && (
              <select
                value={assigneeFilter}
                onChange={(e) => setAssigneeFilter(e.target.value)}
                aria-label="Filtrar por responsável"
                className={selectClass}
              >
                <option value="">Todos responsáveis</option>
                {members.data?.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {m.full_name}
                  </option>
                ))}
              </select>
            )}

            <select
              value={labelFilter}
              onChange={(e) => setLabelFilter(e.target.value)}
              aria-label="Filtrar por etiqueta"
              className={selectClass}
            >
              <option value="">Todas etiquetas</option>
              {labels.data?.map((lbl) => (
                <option key={lbl.id} value={lbl.id}>
                  {lbl.name}
                </option>
              ))}
            </select>

            <select
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value as TaskPriority | "")}
              aria-label="Filtrar por prioridade"
              className={selectClass}
            >
              <option value="">Todas prioridades</option>
              <option value="URGENT">Urgente</option>
              <option value="HIGH">Alta</option>
              <option value="MEDIUM">Média</option>
              <option value="LOW">Baixa</option>
            </select>

            <select
              value={deadlineFilter}
              onChange={(e) => setDeadlineFilter(e.target.value)}
              aria-label="Filtrar por prazo"
              className={selectClass}
            >
              <option value="">Todos prazos</option>
              <option value="OVERDUE">Atrasadas</option>
              <option value="TODAY">Vence hoje</option>
              <option value="TOMORROW">Amanhã</option>
              <option value="UPCOMING">Próximas</option>
              <option value="NO_DUE_DATE">Sem prazo</option>
            </select>

            {viewMode === "list" && (
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as TaskStatus | "")}
                aria-label="Filtrar por status"
                className={selectClass}
              >
                <option value="">Todos status</option>
                <option value="TODO">A fazer</option>
                <option value="IN_PROGRESS">Em andamento</option>
                <option value="IN_REVIEW">Em revisão</option>
                <option value="BLOCKED">Bloqueada</option>
                <option value="DONE">Concluída</option>
              </select>
            )}
          </div>
        </div>
      </Card>

      {tasks.isLoading ? (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3 lg:grid-cols-5">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
          <Skeleton className="h-64 hidden md:block" />
          <Skeleton className="h-64 hidden lg:block" />
          <Skeleton className="h-64 hidden lg:block" />
        </div>
      ) : tasks.isError ? (
        <Card className="p-6">
          <EmptyState
            icon={<ShieldAlert className="h-5 w-5" />}
            title="Erro ao carregar tarefas"
            description="Não foi possível buscar a lista de tarefas."
            action={
              <Button variant="secondary" size="sm" onClick={() => void tasks.refetch()}>
                <RefreshCw className="h-4 w-4" />
                Tentar novamente
              </Button>
            }
          />
        </Card>
      ) : viewMode === "kanban" ? (
        <KanbanBoard
          tasks={filteredItems}
          onSelectTask={setSelectedTask}
          defaultProjectId={projectIdFilter || undefined}
          canWrite={canWrite}
        />
      ) : filteredItems.length === 0 ? (
        <Card className="p-6">
          <EmptyState
            icon={<CheckSquare className="h-5 w-5" />}
            title="Nenhuma tarefa encontrada"
            description="Ajuste os filtros ou crie uma nova tarefa."
            action={
              canWrite ? (
                <Button size="sm" onClick={openCreateTask}>
                  <Plus className="h-4 w-4" />
                  Criar tarefa
                </Button>
              ) : undefined
            }
          />
        </Card>
      ) : (
        <div className="space-y-2.5">
          {filteredItems.map((task) => (
            <TaskCard key={task.id} task={task} onSelect={setSelectedTask} />
          ))}
        </div>
      )}

      <TaskDetailDrawer task={selectedTask} onClose={() => setSelectedTask(null)} />
    </div>
  );
}
