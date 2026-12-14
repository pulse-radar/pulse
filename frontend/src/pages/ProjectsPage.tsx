import { zodResolver } from "@hookform/resolvers/zod";
import { AlertTriangle, CheckCircle2, FolderKanban, Plus, RefreshCw, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";

import { useAuth } from "@/features/auth/AuthProvider";
import { TemplateProjectForm } from "@/features/projects/ProjectTemplates";
import { useCreateProject, useProjects } from "@/features/tasks/api";
import { useTeams } from "@/features/teams/api";
import { ApiError } from "@/shared/lib/api-client";
import { Button, Card, EmptyState, Input, Skeleton, useToast } from "@/shared/ui";

const createProjectSchema = z.object({
  name: z.string().min(2, "Informe o nome do projeto.").max(160),
  description: z.string().max(2000).optional(),
  color: z.string().regex(/^#[0-9A-Fa-f]{6}$/).default("#6366F1"),
});

type CreateProjectForm = z.infer<typeof createProjectSchema>;

const PROJECT_COLORS = ["#6366F1", "#10B981", "#F59E0B", "#EF4444", "#0EA5E9", "#8B5CF6"];

export function ProjectsPage() {
  const navigate = useNavigate();
  const { organization } = useAuth();
  const canManageProjects = organization?.role === "OWNER" || organization?.role === "ADMIN";
  const { toast } = useToast();
  const projects = useProjects();
  const teams = useTeams();
  const createProject = useCreateProject();
  const [showForm, setShowForm] = useState(false);
  const [mode, setMode] = useState<"blank" | "template">("template");
  const [selectedTeamIds, setSelectedTeamIds] = useState<string[]>([]);

  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors },
  } = useForm<CreateProjectForm>({
    resolver: zodResolver(createProjectSchema),
    defaultValues: { name: "", description: "", color: "#6366F1" },
  });

  const selectedColor = watch("color");

  const toggleTeam = (teamId: string) => {
    setSelectedTeamIds((prev) =>
      prev.includes(teamId) ? prev.filter((id) => id !== teamId) : [...prev, teamId],
    );
  };

  const onSubmit = (values: CreateProjectForm) => {
    if (createProject.isPending) return;
    createProject.mutate(
      {
        name: values.name,
        description: values.description?.trim() || undefined,
        color: values.color,
        team_ids: selectedTeamIds,
      },
      {
        onSuccess: (created) => {
          toast({ type: "success", title: "Projeto criado", description: created.name });
          reset();
          setSelectedTeamIds([]);
          setShowForm(false);
        },
        onError: (err) => {
          toast({
            type: "error",
            title: "Erro ao criar projeto",
            description: err instanceof ApiError ? err.message : "Tente novamente.",
          });
        },
      },
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-[var(--text-primary)]">
            Projetos da organização
          </h2>
          <p className="text-sm text-[var(--text-secondary)]">
            Acompanhe o progresso, prazos em risco e equipes associadas.
          </p>
        </div>

        {canManageProjects && (
          <Button type="button" size="sm" onClick={() => setShowForm((prev) => !prev)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            {showForm ? "Fechar formulário" : "Novo projeto"}
          </Button>
        )}
      </div>

      {showForm && canManageProjects && (
        <Card className="p-5">
          <div role="tablist" aria-label="Como criar o projeto" className="mb-5 inline-flex rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-1">
            {([
              ["template", "A partir de um modelo"],
              ["blank", "Em branco"],
            ] as const).map(([value, label]) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={mode === value}
                onClick={() => setMode(value)}
                className={`rounded-[var(--radius-xs)] px-3 py-1.5 text-sm font-medium transition-colors cursor-pointer ${
                  mode === value
                    ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-[var(--shadow-xs)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          {mode === "template" ? (
            <TemplateProjectForm onCancel={() => setShowForm(false)} />
          ) : (
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Input
                label="Nome do projeto"
                placeholder="Ex: Lançamento Q2"
                error={errors.name?.message}
                {...register("name")}
              />
              <div>
                <label className="mb-1.5 block text-sm font-medium text-[var(--text-primary)]">
                  Cor identificadora
                </label>
                <div className="flex items-center gap-2 pt-1">
                  {PROJECT_COLORS.map((color) => (
                    <button
                      key={color}
                      type="button"
                      onClick={() => setValue("color", color)}
                      aria-label={`Selecionar cor ${color}`}
                      className={`h-7 w-7 rounded-full transition-transform cursor-pointer ${
                        selectedColor === color
                          ? "scale-110 ring-2 ring-[var(--accent-primary)] ring-offset-2 ring-offset-[var(--bg-surface)]"
                          : "opacity-80 hover:opacity-100"
                      }`}
                      style={{ backgroundColor: color }}
                    />
                  ))}
                </div>
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-sm font-medium text-[var(--text-primary)]">
                Descrição
              </label>
              <textarea
                rows={2}
                placeholder="Objetivo e escopo do projeto..."
                className="w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--border-focus)] focus:outline-none"
                {...register("description")}
              />
            </div>

            {teams.data && teams.data.length > 0 && (
              <div>
                <label className="mb-1.5 block text-sm font-medium text-[var(--text-primary)]">
                  Equipes vinculadas
                </label>
                <div className="flex flex-wrap gap-1.5">
                  {teams.data.map((tm) => {
                    const active = selectedTeamIds.includes(tm.id);
                    return (
                      <button
                        key={tm.id}
                        type="button"
                        onClick={() => toggleTeam(tm.id)}
                        className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors cursor-pointer ${
                          active
                            ? "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]"
                            : "border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] text-[var(--text-secondary)]"
                        }`}
                      >
                        {tm.name}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            <div className="flex justify-end gap-2">
              <Button type="button" variant="ghost" size="sm" onClick={() => setShowForm(false)}>
                Cancelar
              </Button>
              <Button type="submit" size="sm" loading={createProject.isPending}>
                Criar projeto
              </Button>
            </div>
          </form>
          )}
        </Card>
      )}

      {projects.isLoading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-44" />
          <Skeleton className="h-44" />
          <Skeleton className="h-44" />
        </div>
      ) : projects.isError ? (
        <Card className="p-6">
          <EmptyState
            icon={<ShieldAlert className="h-5 w-5" />}
            title="Erro ao carregar projetos"
            description="Não foi possível buscar os projetos da organização."
            action={
              <Button variant="secondary" size="sm" onClick={() => void projects.refetch()}>
                <RefreshCw className="h-4 w-4" />
                Tentar novamente
              </Button>
            }
          />
        </Card>
      ) : !projects.data?.items.length ? (
        <Card className="p-6">
          <EmptyState
            icon={<FolderKanban className="h-5 w-5" />}
            title="Nenhum projeto criado"
            description="Crie seu primeiro projeto para organizar tarefas por iniciativa."
            action={
              canManageProjects ? (
                <Button size="sm" onClick={() => setShowForm(true)}>
                  <Plus className="h-4 w-4" />
                  Criar projeto
                </Button>
              ) : undefined
            }
          />
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {projects.data.items.map((project) => {
            const ind = project.indicators;
            return (
              <Card
                key={project.id}
                onClick={() => navigate(`/projects/${project.id}`)}
                className="relative flex cursor-pointer flex-col justify-between overflow-hidden p-5 pt-6 transition-colors hover:border-[var(--border-strong)]"
              >
                <span className="absolute inset-x-0 top-0 h-1.5" style={{ backgroundColor: project.color }} />
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <span
                        className="h-3.5 w-3.5 shrink-0 rounded-full"
                        style={{ backgroundColor: project.color }}
                      />
                      <h3 className="truncate text-base font-bold tracking-tight text-[var(--text-primary)]">
                        {project.name}
                      </h3>
                    </div>
                    <span className="shrink-0 rounded-[var(--radius-xs)] bg-[var(--bg-surface-muted)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
                      {project.status}
                    </span>
                  </div>

                  <p className="mt-2 line-clamp-2 text-xs text-[var(--text-secondary)]">
                    {project.description || "Sem descrição cadastrada."}
                  </p>
                </div>

                <div className="mt-4 space-y-3">
                  {ind && (
                    <div>
                      <div className="mb-1 flex items-center justify-between text-xs">
                        <span className="text-[var(--text-muted)]">Progresso</span>
                        <span className="font-mono font-semibold text-[var(--text-primary)]">
                          {ind.progress_percent}%
                        </span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-surface-muted)]">
                        <div
                          className="h-full rounded-full transition-all"
                          style={{
                            width: `${ind.progress_percent}%`,
                            backgroundColor: project.color,
                          }}
                        />
                      </div>
                      <div className="mt-2.5 flex flex-wrap items-center gap-3 text-[11px] text-[var(--text-secondary)]">
                        <span className="inline-flex items-center gap-1">
                          <CheckCircle2 className="h-3.5 w-3.5 text-[var(--state-completed-fg)]" />
                          {ind.completed_tasks}/{ind.total_tasks}
                        </span>
                        {ind.overdue_tasks > 0 && (
                          <span className="inline-flex items-center gap-1 font-medium text-[var(--state-overdue-fg)]">
                            <AlertTriangle className="h-3.5 w-3.5" />
                            {ind.overdue_tasks} atrasada(s)
                          </span>
                        )}
                      </div>
                    </div>
                  )}

                  {project.teams.length > 0 && (
                    <div className="flex flex-wrap gap-1 border-t border-[var(--border-subtle)] pt-2.5">
                      {project.teams.map((tm) => (
                        <span
                          key={tm.id}
                          className="rounded-full bg-[var(--bg-surface-muted)] px-2 py-0.5 text-[10px] font-medium text-[var(--text-secondary)]"
                        >
                          {tm.name}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
