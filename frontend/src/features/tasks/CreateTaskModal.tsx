import { useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { FileUp, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { useAuth } from "@/features/auth/AuthProvider";
import { Button, Input, useToast } from "@/shared/ui";

import { useCreateTask, useOrganizationMembers, useProjects } from "./api";
import { RecurrencePicker, type RecurrenceRule } from "./RecurrencePicker";
import type { TaskPriority, TaskStatus } from "./types";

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
  const { user } = useAuth();
  const { toast } = useToast();
  const createTask = useCreateTask();
  const projects = useProjects();
  const members = useOrganizationMembers();
  const [recurrence, setRecurrence] = useState<RecurrenceRule>(null);

  const {
    register,
    handleSubmit,
    reset,
    watch,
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

  const onSubmit = (values: CreateTaskForm) => {
    if (createTask.isPending) return;

    let dueAtIso: string | null = null;
    if (values.dueDate) {
      const time = values.dueTime && values.dueTime.trim() ? values.dueTime : "18:00";
      const localDate = new Date(`${values.dueDate}T${time}:00`);
      if (!Number.isNaN(localDate.getTime())) {
        dueAtIso = localDate.toISOString();
      }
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
                <Button type="submit" variant="primary" loading={createTask.isPending}>
                  Criar tarefa
                </Button>
              </div>
            </form>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

