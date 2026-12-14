import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  Clock,
  FileUp,
  FolderKanban,
  LayoutGrid,
  LayoutTemplate,
  Paperclip,
  Pencil,
  List,
  Plus,
  Users,
} from "lucide-react";
import { useState } from "react";
import { useNavigate, useOutletContext, useParams } from "react-router-dom";

import { useQuery } from "@tanstack/react-query";

import { AttachmentsPanel, type Attachment } from "@/features/attachments/AttachmentsPanel";
import { useAuth } from "@/features/auth/AuthProvider";
import { ExportButtons } from "@/features/exports/ExportMenu";
import { useSaveAsTemplate } from "@/features/projects/ProjectTemplates";
import { useProject, useTasks, useUpdateProject } from "@/features/tasks/api";
import { KanbanBoard } from "@/features/tasks/KanbanBoard";
import { TaskCard } from "@/features/tasks/TaskCard";
import { TaskDetailDrawer } from "@/features/tasks/TaskDetailDrawer";
import type { TaskItem } from "@/features/tasks/types";
import { apiRequest } from "@/shared/lib/api-client";
import { Button, Card, EmptyState, Skeleton, useToast } from "@/shared/ui";

export function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();
  const { organization } = useAuth();
  const canWrite = (organization?.role ?? "MEMBER") !== "VIEWER";
  const isAdmin = organization?.role === "OWNER" || organization?.role === "ADMIN";
  const saveTemplate = useSaveAsTemplate();
  const [showFiles, setShowFiles] = useState(false);
  const [editingName, setEditingName] = useState(false);
  const [projectName, setProjectName] = useState("");
  const updateProject = useUpdateProject();
  const projectFiles = useQuery({
    queryKey: ["attachments", "project", projectId],
    queryFn: () => apiRequest<Attachment[]>(`/api/v1/projects/${projectId}/attachments`),
    enabled: Boolean(projectId),
  });
  const { toast } = useToast();
  const { openCreateTask } = useOutletContext<{ openCreateTask: () => void }>();

  const projectQuery = useProject(projectId);
  const tasksQuery = useTasks({ project_id: projectId, limit: 200 });

  const [viewMode, setViewMode] = useState<"kanban" | "list">("kanban");
  const [selectedTask, setSelectedTask] = useState<TaskItem | null>(null);

  if (projectQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-28" />
        <Skeleton className="h-72" />
      </div>
    );
  }

  if (projectQuery.isError || !projectQuery.data) {
    return (
      <Card className="p-6">
        <EmptyState
          icon={<FolderKanban className="h-5 w-5" />}
          title="Projeto não encontrado"
          description="O projeto solicitado não existe ou você não tem acesso."
          action={
            <Button variant="secondary" size="sm" onClick={() => navigate("/projects")}>
              <ArrowLeft className="h-4 w-4" />
              Voltar para projetos
            </Button>
          }
        />
      </Card>
    );
  }

  const project = projectQuery.data;
  const ind = project.indicators;
  const items = tasksQuery.data?.items ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <Button variant="ghost" size="sm" onClick={() => navigate("/projects")}>
            <ArrowLeft className="h-4 w-4" />
            Projetos
          </Button>
          <span
            className="h-4 w-4 shrink-0 rounded-full"
            style={{ backgroundColor: project.color }}
          />
          <div className="min-w-0">
            {editingName && isAdmin ? (
              <form
                className="flex flex-wrap items-center gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  const name = projectName.trim();
                  if (name.length < 2 || name === project.name || updateProject.isPending) {
                    if (name === project.name) setEditingName(false);
                    return;
                  }
                  updateProject.mutate(
                    { projectId: project.id, payload: { name } },
                    {
                      onSuccess: (updated) => {
                        setProjectName(updated.name);
                        setEditingName(false);
                        toast({ type: "success", title: "Projeto renomeado", description: updated.name });
                      },
                      onError: (err) => toast({
                        type: "error",
                        title: "Não foi possível renomear",
                        description: err instanceof Error ? err.message : "Tente novamente.",
                      }),
                    },
                  );
                }}
              >
                <input
                  autoFocus
                  aria-label="Novo nome do projeto"
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  maxLength={160}
                  minLength={2}
                  className="min-w-[180px] rounded-lg border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 py-1.5 text-base font-semibold text-[var(--text-primary)] focus:border-[var(--border-focus)] focus:outline-none"
                />
                <Button type="submit" size="sm" loading={updateProject.isPending}>Salvar</Button>
                <Button type="button" size="sm" variant="ghost" onClick={() => setEditingName(false)}>Cancelar</Button>
              </form>
            ) : (
              <div className="flex items-center gap-2">
                <h1 className="truncate text-xl font-bold tracking-tight text-[var(--text-primary)]">
                  {project.name}
                </h1>
                {isAdmin && (
                  <button
                    type="button"
                    aria-label="Editar nome do projeto"
                    title="Editar nome do projeto"
                    onClick={() => { setProjectName(project.name); setEditingName(true); }}
                    className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-[var(--text-muted)] hover:bg-[var(--bg-surface-muted)] hover:text-[var(--text-primary)]"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            )}
            {project.description && (
              <p className="truncate text-xs text-[var(--text-secondary)]">
                {project.description}
              </p>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface-muted)] p-0.5">
            <button
              type="button"
              onClick={() => setViewMode("kanban")}
              className={`inline-flex items-center gap-1.5 rounded-[var(--radius-xs)] px-2.5 py-1 text-xs font-medium cursor-pointer ${
                viewMode === "kanban"
                  ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              <LayoutGrid className="h-3.5 w-3.5" />
              Kanban
            </button>
            <button
              type="button"
              onClick={() => setViewMode("list")}
              className={`inline-flex items-center gap-1.5 rounded-[var(--radius-xs)] px-2.5 py-1 text-xs font-medium cursor-pointer ${
                viewMode === "list"
                  ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              <List className="h-3.5 w-3.5" />
              Lista
            </button>
          </div>

          <ExportButtons filters={{ project_id: project.id, title: `Projeto ${project.name}` }} />

          {canWrite && (
            <>
              {isAdmin && (
              <Button
                variant="ghost"
                size="sm"
                loading={saveTemplate.isPending}
                onClick={() =>
                  saveTemplate.mutate(
                    { project_id: project.id },
                    {
                      onSuccess: (t) => toast({ type: "success", title: "Modelo salvo", description: `"${t.name}" com ${t.items.length} tarefas` }),
                      onError: (err) =>
                        toast({ type: "error", title: "Não foi possível salvar", description: err instanceof Error ? err.message : "Tente novamente." }),
                    },
                  )
                }
              >
                <LayoutTemplate className="h-4 w-4" />
                Salvar como modelo
              </Button>
              )}
              <Button variant="secondary" size="sm" onClick={() => navigate(`/import?project_id=${project.id}`)}>
                <FileUp className="h-4 w-4" />
                Importar tarefas
              </Button>
              <Button size="sm" onClick={openCreateTask}>
                <Plus className="h-4 w-4" />
                Nova tarefa
              </Button>
            </>
          )}
        </div>
      </div>

      {ind && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Card className="p-4">
            <p className="text-xs text-[var(--text-muted)]">Progresso</p>
            <p className="mt-1 font-mono text-xl font-bold text-[var(--text-primary)]">
              {ind.progress_percent}%
            </p>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-surface-muted)]">
              <div
                className="h-full rounded-full"
                style={{ width: `${ind.progress_percent}%`, backgroundColor: project.color }}
              />
            </div>
          </Card>

          <Card className="p-4">
            <p className="flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
              <CheckCircle2 className="h-3.5 w-3.5 text-[var(--state-completed-fg)]" />
              Concluídas
            </p>
            <p className="mt-1 font-mono text-xl font-bold text-[var(--text-primary)]">
              {ind.completed_tasks}{" "}
              <span className="text-xs font-normal text-[var(--text-muted)]">
                de {ind.total_tasks}
              </span>
            </p>
          </Card>

          <Card className="p-4">
            <p className="flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
              <Clock className="h-3.5 w-3.5 text-[var(--state-tomorrow-fg)]" />
              Em risco
            </p>
            <p className="mt-1 font-mono text-xl font-bold text-[var(--text-primary)]">
              {ind.at_risk_tasks}
            </p>
          </Card>

          <Card className="p-4">
            <p className="flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
              <AlertTriangle className="h-3.5 w-3.5 text-[var(--state-overdue-fg)]" />
              Atrasadas
            </p>
            <p className="mt-1 font-mono text-xl font-bold text-[var(--state-overdue-fg)]">
              {ind.overdue_tasks}
            </p>
          </Card>
        </div>
      )}

      {project.teams.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--text-secondary)]">
          <span className="inline-flex items-center gap-1 font-medium text-[var(--text-muted)]">
            <Users className="h-3.5 w-3.5" />
            Equipes:
          </span>
          {project.teams.map((tm) => (
            <span
              key={tm.id}
              className="rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-0.5 font-medium"
            >
              {tm.name}
            </span>
          ))}
        </div>
      )}

      <Card className="p-0">
        <button
          type="button"
          onClick={() => setShowFiles((v) => !v)}
          aria-expanded={showFiles}
          className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left cursor-pointer"
        >
          <span className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <Paperclip className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
            Arquivos do projeto
            {(projectFiles.data?.length ?? 0) > 0 && (
              <span className="rounded-full bg-[var(--bg-surface-muted)] px-2 py-0.5 font-mono text-xs text-[var(--text-secondary)]">
                {projectFiles.data?.length}
              </span>
            )}
          </span>
          <ChevronDown className={`h-4 w-4 text-[var(--text-muted)] transition-transform ${showFiles ? "rotate-180" : ""}`} aria-hidden="true" />
        </button>
        {showFiles && (
          <div className="border-t border-[var(--border-subtle)] p-4">
            <AttachmentsPanel owner={{ kind: "project", id: project.id }} canWrite={canWrite} />
          </div>
        )}
      </Card>

      {tasksQuery.isLoading ? (
        <Skeleton className="h-64" />
      ) : viewMode === "kanban" ? (
        <KanbanBoard
          tasks={items}
          onSelectTask={setSelectedTask}
          defaultProjectId={project.id}
          canWrite={canWrite}
        />
      ) : items.length === 0 ? (
        <Card className="p-6">
          <EmptyState
            icon={<FolderKanban className="h-5 w-5" />}
            title="Nenhuma tarefa neste projeto"
            description="Crie tarefas para acompanhar o progresso do projeto."
          />
        </Card>
      ) : (
        <div className="space-y-2.5">
          {items.map((task) => (
            <TaskCard key={task.id} task={task} onSelect={setSelectedTask} />
          ))}
        </div>
      )}

      <TaskDetailDrawer task={selectedTask} onClose={() => setSelectedTask(null)} />
    </div>
  );
}

