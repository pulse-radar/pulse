import { useEffect, useMemo, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { CheckSquare, FileUp, LayoutTemplate, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { useAuth } from "@/features/auth/AuthProvider";
import { useInstantiateTaskTemplate, useTemplates } from "@/features/projects/ProjectTemplates";
import { cn } from "@/shared/lib/cn";
import { Button, Input, useToast } from "@/shared/ui";

import { useCreateTask, useOrganizationMembers, useProjects, useUpdateTask } from "./api";
import { RecurrencePicker, type RecurrenceRule } from "./RecurrencePicker";
import type { TaskPriority, TaskStatus, TaskUpdatePayload } from "./types";

const createTaskSchema = z.object({
  title: z.string().min(2, "Informe um título (mínimo 2 caracteres).").max(255),
  description: z.string().max(5000).optional(),
  project_id: z.string().optional(),
  status: z.enum(["TODO", "IN_PROGRESS", "IN_REVIEW", "DONE"]),
  priority: z.enum(["LOW", "MEDIUM", "HIGH", "URGENT"]),
  dueDate: z.string().optional(),
  dueTime: z.string().optional(),
  assignee_id: z.string().optional(),
});

type CreateTaskForm = z.infer<typeof createTaskSchema>;

export interface CreateTaskModalProps {
  open: boolean;
  onClose: () => void;
  defaultProjectId?: string;
  /** Alternative to manual creation: open the Smart Import flow. */
  onImport?: () => void;
}

export function CreateTaskModal({ open, onClose, defaultProjectId, onImport }: CreateTaskModalProps) {
  const { user, organization } = useAuth();
  const { toast } = useToast();
  const createTask = useCreateTask();
  const projects = useProjects();
  const members = useOrganizationMembers();
  const [recurrence, setRecurrence] = useState<RecurrenceRule>(null);
  const [requiresApproval, setRequiresApproval] = useState(false);
  const queryClient = useQueryClient();
  const canWrite = organization?.role !== "VIEWER";
  const taskTemplates = useTemplates("TASK", false, open && canWrite);
  const fromTemplate = useInstantiateTaskTemplate();
  const updateTask = useUpdateTask();
  const [templateId, setTemplateId] = useState<string | null>(null);
  // One id per opening: a double click or a retry never creates the task twice.
  const [requestId, setRequestId] = useState("");
  const template = useMemo(() => taskTemplates.data?.find((t) => t.id === templateId) ?? null, [taskTemplates.data, templateId]);

  const {
    register,
    handleSubmit,
    reset,
    watch,
    getValues,
    setValue,
    formState: { errors },
  } = useForm<CreateTaskForm>({
    resolver: zodResolver(createTaskSchema),
    defaultValues: {
      title: "",
      description: "",
      project_id: defaultProjectId ?? "",
      status: "TODO",
      priority: "MEDIUM",
      dueDate: "",
      dueTime: "18:00",
      assignee_id: user?.id ?? "",
    },
  });

  useEffect(() => {
    if (open) {
      reset({
        title: "",
        description: "",
        project_id: defaultProjectId ?? "",
        status: "TODO",
        priority: "MEDIUM",
        dueDate: "",
        dueTime: "18:00",
        assignee_id: user?.id ?? "",
      });
      setRecurrence(null);
      setRequiresApproval(false);
      setTemplateId(null);
      setRequestId(typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : String(Date.now()));
    }
  }, [open, defaultProjectId, user?.id, reset]);
  const dueDateValue = watch("dueDate");

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  const pickTemplate = (id: string) => {
    const next = id === templateId ? null : id;
    const prevTitle = template?.items[0]?.title;
    const picked = taskTemplates.data?.find((t) => t.id === next)?.items[0];
    const title = getValues("title").trim();
    if (picked && (!title || title === prevTitle)) setValue("title", picked.title);
    if (!picked && prevTitle && title === prevTitle) setValue("title", "");
    if (picked) setValue("priority", picked.priority);
    setRequiresApproval(Boolean(picked?.requires_approval));
    setTemplateId(next);
  };

  const submitFromTemplate = async (values: CreateTaskForm, dueAtIso: string | null) => {
    if (!template) return;
    const item = template.items[0];
    let startDate: string | null = null;
    if (values.dueDate) {
      const [y, m, d] = values.dueDate.split("-").map(Number);
      const start = new Date(y, m - 1, d - item.offset_days);
      startDate = `${start.getFullYear()}-${String(start.getMonth() + 1).padStart(2, "0")}-${String(start.getDate()).padStart(2, "0")}`;
    }
    try {
      const { task_id } = await fromTemplate.mutateAsync({
        template_id: template.id,
        title: values.title.trim(),
        project_id: values.project_id || null,
        assignee_id: values.assignee_id || null,
        start_date: startDate,
        request_id: requestId,
      });
      // What the person changed on top of the template.
      const patch: TaskUpdatePayload = {};
      if (dueAtIso) patch.due_at = dueAtIso;
      if (values.description?.trim()) patch.description = values.description.trim();
      if (values.priority !== item.priority) patch.priority = values.priority as TaskPriority;
      if (values.status !== "TODO") patch.status = values.status as TaskStatus;
      if (recurrence) patch.recurrence = recurrence;
      if (requiresApproval && !template.items[0].requires_approval) patch.requires_approval = true;
      if (Object.keys(patch).length) {
        try {
          await updateTask.mutateAsync({ taskId: task_id, payload: patch });
        } catch (err) {
          toast({
            type: "error",
            title: "Tarefa criada, mas alguns campos não foram aplicados",
            description: err instanceof Error ? err.message : "Ajuste na tarefa.",
          });
        }
      }
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast({
        type: "success",
        title: "Tarefa criada a partir do modelo",
        description: `${values.title.trim()} · checklist com ${item.checklist.length} itens`,
      });
      onClose();
    } catch (err) {
      toast({ type: "error", title: "Não conseguimos salvar sua tarefa", description: err instanceof Error ? err.message : "Tente novamente." });
    }
  };

  const onSubmit = (values: CreateTaskForm) => {
    if (createTask.isPending || fromTemplate.isPending) return;

    let dueAtIso: string | null = null;
    if (values.dueDate) {
      const time = values.dueTime && values.dueTime.trim() ? values.dueTime : "18:00";
      const localDate = new Date(`${values.dueDate}T${time}:00`);
      if (!Number.isNaN(localDate.getTime())) {
        dueAtIso = localDate.toISOString();
      }
    }

    if (template) {
      void submitFromTemplate(values, dueAtIso);
      return;
    }

    createTask.mutate(
      {
        title: values.title,
        description: values.description?.trim() ? values.description.trim() : null,
        project_id: values.project_id ? values.project_id : null,
        status: values.status as TaskStatus,
        priority: values.priority as TaskPriority,
        due_at: dueAtIso,
        assignee_id: values.assignee_id ? values.assignee_id : null,
        recurrence,
        requires_approval: requiresApproval,
      },
      {
        onSuccess: (created) => {
          toast({
            type: "success",
            title: "Tarefa criada",
            description: created.title,
          });
          onClose();
        },
        onError: (err) => {
          toast({
            type: "error",
            title: "Não conseguimos salvar sua tarefa",
            description: err instanceof Error ? err.message : "Tente novamente.",
          });
        },
      },
    );
  };

  return (
    <AnimatePresence>
      {open && (
        <div
          className="fixed inset-0 z-[var(--z-modal)] flex items-end justify-center sm:items-center sm:p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-task-title"
        >
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/55 backdrop-blur-xs"
          />

          <motion.div
            initial={{ opacity: 0, y: 18, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.98 }}
            transition={{ duration: 0.2 }}
            className="relative z-10 w-full max-w-xl rounded-t-[var(--radius-xl)] border border-[var(--border-default)] bg-[var(--bg-surface)] p-5 shadow-[var(--shadow-lg)] sm:rounded-[var(--radius-xl)] sm:p-6 max-h-[92dvh] overflow-y-auto"
          >
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 id="create-task-title" className="text-lg font-bold text-[var(--text-primary)]">
                  Nova tarefa
                </h2>
                <p className="text-xs text-[var(--text-secondary)]">
                  Registre o compromisso no PULSE para monitorar prazo e risco.
                </p>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Fechar modal"
                className="flex h-10 w-10 items-center justify-center rounded-[var(--radius-sm)] text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)] cursor-pointer"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-4" noValidate>
              {(taskTemplates.data?.length ?? 0) > 0 && (
                <div>
                  <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)]">
                    <LayoutTemplate className="h-3.5 w-3.5" aria-hidden="true" />
                    Começar de um modelo (opcional)
                  </p>
                  <div role="group" aria-label="Modelos de tarefa" className="flex max-h-[5.25rem] flex-wrap gap-2 overflow-y-auto">
                    {taskTemplates.data?.map((t) => (
                      <button
                        key={t.id}
                        type="button"
                        aria-pressed={t.id === templateId}
                        onClick={() => pickTemplate(t.id)}
                        className={cn(
                          "min-h-9 shrink-0 rounded-full border px-3 text-xs font-medium transition-colors cursor-pointer",
                          t.id === templateId
                            ? "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]"
                            : "border-[var(--border-default)] text-[var(--text-secondary)] hover:border-[var(--accent-primary)]",
                        )}
                      >
                        {t.name}
                      </button>
                    ))}
                  </div>
                  {template && (
                    <p className="mt-1.5 flex items-start gap-1.5 text-[11px] text-[var(--text-muted)]">
                      <CheckSquare className="mt-px h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>
                        Vem com checklist de {template.items[0].checklist.length} itens
                        {(template.items[0].required_checklist?.length ?? 0) > 0 &&
                          ` (${template.items[0].required_checklist?.length} obrigatórios para concluir)`}
                        {!dueDateValue && ` · prazo sugerido: daqui a ${template.items[0].offset_days} dia(s)`}
                      </span>
                    </p>
                  )}
                </div>
              )}
              <Input
                label="Título *"
                placeholder="Ex.: Confirmar transporte e documentação"
                autoFocus
                error={errors.title?.message}
                {...register("title")}
              />

              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="task-description"
                  className="text-xs font-medium text-[var(--text-secondary)]"
                >
                  Descrição
                </label>
                <textarea
                  id="task-description"
                  rows={3}
                  placeholder="Contexto operacional, critérios ou observações..."
                  className="w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-ring)]"
                  {...register("description")}
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="flex flex-col gap-1.5">
                  <label htmlFor="task-status" className="text-xs font-medium text-[var(--text-secondary)]">
                    Status
                  </label>
                  <select
                    id="task-status"
                    className="min-h-11 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-ring)]"
                    {...register("status")}
                  >
                    <option value="TODO">A fazer</option>
                    <option value="IN_PROGRESS">Em andamento</option>
                    <option value="IN_REVIEW">Em revisão</option>
                    <option value="DONE">Concluído</option>
                  </select>
                </div>

                <div className="flex flex-col gap-1.5">
                  <label htmlFor="task-priority" className="text-xs font-medium text-[var(--text-secondary)]">
                    Prioridade
                  </label>
                  <select
                    id="task-priority"
                    className="min-h-11 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-ring)]"
                    {...register("priority")}
                  >
                    <option value="LOW">Baixa</option>
                    <option value="MEDIUM">Média</option>
                    <option value="HIGH">Alta</option>
                    <option value="URGENT">Urgente</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <Input label="Data de vencimento" type="date" {...register("dueDate")} />
                <Input label="Horário" type="time" {...register("dueTime")} />
              </div>

              <RecurrencePicker
                id="task-recurrence"
                value={recurrence}
                onChange={setRecurrence}
                anchor={dueDateValue ? new Date(`${dueDateValue}T12:00:00`) : null}
              />

              <label className="flex min-h-10 items-center gap-2.5 text-sm text-[var(--text-secondary)] cursor-pointer">
                <input
                  type="checkbox"
                  className="h-4 w-4 accent-[var(--accent-primary)]"
                  checked={requiresApproval}
                  onChange={(e) => setRequiresApproval(e.target.checked)}
                />
                Exige aprovação do gestor ao concluir
              </label>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="flex flex-col gap-1.5">
                  <label htmlFor="task-project" className="text-xs font-medium text-[var(--text-secondary)]">
                    Projeto (opcional)
                  </label>
                  <select
                    id="task-project"
                    className="min-h-11 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-ring)]"
                    {...register("project_id")}
                  >
                    <option value="">Sem projeto</option>
                    {projects.data?.items.map((proj) => (
                      <option key={proj.id} value={proj.id}>
                        {proj.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex flex-col gap-1.5">
                  <label htmlFor="task-assignee" className="text-xs font-medium text-[var(--text-secondary)]">
                    Responsável principal
                  </label>
                  <select
                    id="task-assignee"
                    className="min-h-11 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-ring)]"
                    {...register("assignee_id")}
                  >
                    <option value="">Não atribuído</option>
                    {members.data?.map((m) => (
                      <option key={m.user_id} value={m.user_id}>
                        {m.full_name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {onImport && (
                <button
                  type="button"
                  onClick={onImport}
                  className="flex min-h-11 w-full items-center gap-2 rounded-[var(--radius-sm)] border border-dashed border-[var(--border-default)] px-3 text-left text-xs text-[var(--text-secondary)] hover:border-[var(--accent-primary)] hover:text-[var(--accent-primary)] cursor-pointer"
                >
                  <FileUp className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>
                    Tem várias tarefas? <strong className="font-semibold">Importe de planilha, PDF ou texto</strong>
                  </span>
                </button>
              )}

              <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-end">
                <Button type="button" variant="secondary" onClick={onClose}>
                  Cancelar
                </Button>
                <Button type="submit" variant="primary" loading={createTask.isPending || fromTemplate.isPending}>
                  {template ? "Criar do modelo" : "Criar tarefa"}
                </Button>
              </div>
            </form>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

