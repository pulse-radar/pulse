import {
  Asterisk,
  Activity,
  Check,
  CheckSquare,
  GitBranch,
  LayoutTemplate,
  Lock,
  MessageSquare,
  Pencil,
  Plus,
  ShieldAlert,
  Tag,
  Trash2,
  Users,
  X,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";

import { useQuery, useQueryClient } from "@tanstack/react-query";

import { AttachmentsPanel, type Attachment } from "@/features/attachments/AttachmentsPanel";
import { CommentFilePicker, CommentFiles, uploadCommentFiles } from "@/features/attachments/CommentAttachments";
import { ApprovalBanner } from "@/features/approvals/ApprovalBanner";
import { wentToApproval } from "@/features/approvals/api";
import { actionLabel } from "@/features/audit/labels";
import { useAuth } from "@/features/auth/AuthProvider";
import { useSaveTaskAsTemplate } from "@/features/projects/ProjectTemplates";
import { useTeams } from "@/features/teams/api";
import { ApiError, apiRequest } from "@/shared/lib/api-client";
import { cn } from "@/shared/lib/cn";
import { Button, DeadlineBadge, ProgressBar, useToast, type DeadlineState } from "@/shared/ui";

import {
  useAddChecklistItem,
  useAddComment,
  useAddDependency,
  useAssignLabel,
  useChecklist,
  useComments,
  useCreateLabel,
  useDeleteChecklistItem,
  useDeleteComment,
  useDeleteTask,
  useDependencies,
  useLabels,
  useOrganizationMembers,
  useProjects,
  useRemoveDependency,
  useRemoveLabel,
  useSetTaskParticipants,
  useTask,
  useTaskActivities,
  useTasks,
  useUpdateChecklistItem,
  useUpdateComment,
  useUpdateTask,
} from "./api";
import { RecurrencePicker, type RecurrenceRule } from "./RecurrencePicker";
import type { TaskItem, TaskPriority, TaskStatus } from "./types";

type DrawerTab = "overview" | "checklist" | "attachments" | "dependencies" | "comments" | "activities";

function toDateTimeLocal(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
}

export interface TaskDetailDrawerProps {
  task: TaskItem | null;
  onClose: () => void;
}

export function TaskDetailDrawer({ task: initialTask, onClose }: TaskDetailDrawerProps) {
  const { user, organization } = useAuth();
  const { toast } = useToast();
  const role = organization?.role ?? "MEMBER";
  const canWrite = role !== "VIEWER";
  const isAdmin = role === "OWNER" || role === "ADMIN";

  const { data: liveTask } = useTask(initialTask?.id ?? null);
  const task = liveTask ?? initialTask;

  const [tab, setTab] = useState<DrawerTab>("overview");
  const attachmentsQuery = useQuery({
    queryKey: ["attachments", "task", initialTask?.id],
    queryFn: () => apiRequest<Attachment[]>(`/api/v1/tasks/${initialTask?.id}/attachments`),
    enabled: Boolean(initialTask?.id),
  });
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [status, setStatus] = useState<TaskStatus>("TODO");
  const [priority, setPriority] = useState<TaskPriority>("MEDIUM");
  const [projectId, setProjectId] = useState("");
  const [teamId, setTeamId] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [dueAt, setDueAt] = useState("");
  const [recurrence, setRecurrence] = useState<RecurrenceRule>(null);
  const [overrideBlocked, setOverrideBlocked] = useState(false);
  const [requiresApproval, setRequiresApproval] = useState(false);

  const [newLabelName, setNewLabelName] = useState("");
  const [newLabelColor, setNewLabelColor] = useState("#6366F1");
  const [showNewLabel, setShowNewLabel] = useState(false);

  const [newChecklistTitle, setNewChecklistTitle] = useState("");
  const [newChecklistRequired, setNewChecklistRequired] = useState(false);
  const [newChecklistDate, setNewChecklistDate] = useState("");
  const [editingItemId, setEditingItemId] = useState<string | null>(null);
  const [editingItemTitle, setEditingItemTitle] = useState("");

  const [selectedDepTaskId, setSelectedDepTaskId] = useState("");

  const [newComment, setNewComment] = useState("");
  const [commentFiles, setCommentFiles] = useState<File[]>([]);
  const [sendingFiles, setSendingFiles] = useState(false);
  const queryClient = useQueryClient();
  const [editingCommentId, setEditingCommentId] = useState<string | null>(null);
  const [editingCommentText, setEditingCommentText] = useState("");

  const updateTask = useUpdateTask();
  const deleteTask = useDeleteTask();
  const saveAsTemplate = useSaveTaskAsTemplate();
  const setParticipants = useSetTaskParticipants();
  const { data: projectsData } = useProjects();
  const { data: teamsData } = useTeams();
  const { data: members } = useOrganizationMembers();
  const { data: labelsData } = useLabels();
  const createLabel = useCreateLabel();
  const assignLabel = useAssignLabel();
  const removeLabel = useRemoveLabel();

  const taskId = task?.id ?? "";
  const { data: checklist } = useChecklist(task?.id ?? null);
  const addChecklist = useAddChecklistItem(taskId);
  const updateChecklist = useUpdateChecklistItem(taskId);
  const deleteChecklist = useDeleteChecklistItem(taskId);

  const { data: deps } = useDependencies(task?.id ?? null);
  const { data: allTasksData } = useTasks({ limit: 100 });
  const addDependency = useAddDependency(taskId);
  const removeDependency = useRemoveDependency(taskId);

  const { data: comments } = useComments(task?.id ?? null);
  const addComment = useAddComment(taskId);
  const updateComment = useUpdateComment(taskId);
  const deleteComment = useDeleteComment(taskId);

  const { data: activities } = useTaskActivities(task?.id ?? null);

  useEffect(() => {
    if (task) {
      setTitle(task.title);
      setDescription(task.description ?? "");
      setStatus(task.status);
      setPriority(task.priority);
      setProjectId(task.project_id ?? "");
      setTeamId(task.team_id ?? "");
      setAssigneeId(task.assignee?.id ?? "");
      setDueAt(toDateTimeLocal(task.due_at));
      setRecurrence(task.recurrence ?? null);
      setRequiresApproval(Boolean(task.requires_approval));
      setOverrideBlocked(false);
    }
  }, [task?.id, task?.version]);

  useEffect(() => {
    setTab("overview");
  }, [initialTask?.id]);

  useEffect(() => {
    if (!initialTask) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [initialTask, onClose]);

  const availableDepCandidates = useMemo(() => {
    if (!task || !allTasksData?.items) return [];
    const existingIds = new Set((deps?.blocked_by ?? []).map((d) => d.task_id));
    return allTasksData.items.filter((t) => t.id !== task.id && !existingIds.has(t.id));
  }, [task, allTasksData?.items, deps?.blocked_by]);

  const handleSaveOverview = (e: React.FormEvent) => {
    e.preventDefault();
    if (!task || !canWrite) return;

    updateTask.mutate(
      {
        taskId: task.id,
        payload: {
          title: title.trim(),
          description: description.trim() || null,
          status,
          priority,
          project_id: projectId || null,
          clear_project: !projectId && Boolean(task.project_id),
          team_id: teamId || null,
          clear_team: !teamId && Boolean(task.team_id),
          assignee_id: assigneeId || null,
          clear_assignee: !assigneeId && Boolean(task.assignee),
          due_at: dueAt ? new Date(dueAt).toISOString() : null,
          clear_due_at: !dueAt && Boolean(task.due_at),
          recurrence: recurrence ?? undefined,
          clear_recurrence: !recurrence && Boolean(task.recurrence),
          expected_version: task.version,
          override_blocked: overrideBlocked,
          requires_approval: requiresApproval !== Boolean(task.requires_approval) ? requiresApproval : undefined,
        },
      },
      {
        onSuccess: (updated) => {
          if (wentToApproval(task, updated)) {
            toast({ type: "success", title: "Enviada para aprovação do gestor", description: "Você será avisado quando for aprovada." });
            return;
          }
          toast({ type: "success", title: "Alterações salvas" });
        },
        onError: (err) => {
          toast({
            type: "error",
            title: "Não foi possível salvar",
            description: err instanceof ApiError ? err.message : "Tente novamente.",
          });
        },
      },
    );
  };

  const handleDelete = () => {
    if (!task || !canWrite) return;
    deleteTask.mutate(task.id, {
      onSuccess: () => {
        toast({ type: "success", title: "Tarefa removida" });
        onClose();
      },
      onError: (err) => {
        toast({
          type: "error",
          title: "Erro ao remover tarefa",
          description: err instanceof ApiError ? err.message : "Sem permissão.",
        });
      },
    });
  };

  const handleSaveAsTemplate = () => {
    if (!task || !isAdmin) return;
    const name = window.prompt("Nome do modelo de tarefa", task.title)?.trim();
    if (!name) return;
    saveAsTemplate.mutate(
      { task_id: task.id, name },
      {
        onSuccess: (tpl) =>
          toast({ type: "success", title: "Modelo salvo", description: `"${tpl.name}" aparece em Nova tarefa → Começar de um modelo.` }),
        onError: (err) =>
          toast({ type: "error", title: "Não foi possível salvar o modelo", description: err instanceof ApiError ? err.message : "Tente novamente." }),
      },
    );
  };

  const handleToggleLabel = (labelId: string, assigned: boolean) => {
    if (!task || !canWrite) return;
    if (assigned) {
      removeLabel.mutate({ taskId: task.id, labelId });
    } else {
      assignLabel.mutate({ taskId: task.id, labelId });
    }
  };

  const handleCreateAndAssignLabel = (e: React.FormEvent) => {
    e.preventDefault();
    if (!task || newLabelName.trim().length === 0) return;
    createLabel.mutate(
      { name: newLabelName.trim(), color: newLabelColor },
      {
        onSuccess: (created) => {
          assignLabel.mutate({ taskId: task.id, labelId: created.id });
          setNewLabelName("");
          setShowNewLabel(false);
        },
        onError: (err) => {
          toast({
            type: "error",
            title: "Erro ao criar etiqueta",
            description: err instanceof ApiError ? err.message : "Verifique o nome.",
          });
        },
      },
    );
  };

  const handleToggleParticipant = (userId: string) => {
    if (!task || !canWrite) return;
    const current = new Set(task.participants.map((p) => p.user_id));
    if (current.has(userId)) {
      current.delete(userId);
    } else {
      current.add(userId);
    }
    setParticipants.mutate({ taskId: task.id, participantIds: Array.from(current) });
  };

  const handleAddChecklist = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newChecklistTitle.trim()) return;
    addChecklist.mutate(
      { title: newChecklistTitle.trim(), is_required: newChecklistRequired, due_date: newChecklistDate || null },
      {
        onSuccess: () => {
          setNewChecklistTitle("");
          setNewChecklistRequired(false);
          setNewChecklistDate("");
        },
      },
    );
  };

  const handleAddDependency = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDepTaskId) return;
    addDependency.mutate(selectedDepTaskId, {
      onSuccess: () => {
        setSelectedDepTaskId("");
        toast({ type: "success", title: "Dependência adicionada" });
      },
      onError: (err) => {
        toast({
          type: "error",
          title: "Não foi possível vincular dependência",
          description: err instanceof ApiError ? err.message : "Erro inesperado.",
        });
      },
    });
  };

  const commentFilesById = useMemo(() => {
    const map = new Map<string, Attachment[]>();
    for (const a of attachmentsQuery.data ?? []) {
      if (a.comment_id) map.set(a.comment_id, [...(map.get(a.comment_id) ?? []), a]);
    }
    return map;
  }, [attachmentsQuery.data]);

  const handleAddComment = (e: React.FormEvent) => {
    e.preventDefault();
    const text = newComment.trim();
    if ((!text && !commentFiles.length) || addComment.isPending || sendingFiles) return;
    const files = commentFiles;
    const content = text || (files.length === 1 ? `📎 ${files[0].name}` : `📎 ${files.length} arquivos`);
    addComment.mutate(content, {
      onSuccess: async (created) => {
        setNewComment("");
        setCommentFiles([]);
        if (!files.length || !task) return;
        setSendingFiles(true);
        const failed = await uploadCommentFiles(task.id, created.id, files);
        setSendingFiles(false);
        void queryClient.invalidateQueries({ queryKey: ["attachments", "task", task.id] });
        void queryClient.invalidateQueries({ queryKey: ["tasks"] });
        if (failed.length) toast({ type: "error", title: "Alguns arquivos não foram enviados", description: failed.join(" · ") });
      },
    });
  };

  const requiredOpen = (checklist ?? []).filter((i) => i.is_required && !i.is_completed).length;
  const todayIso = new Date().toISOString().slice(0, 10);
  const formatItemDate = (iso: string) =>
    new Date(`${iso}T12:00:00`).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });

  const selectClass =
    "h-9 w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--text-primary)] focus:border-[var(--border-focus)] focus:outline-none";

  const tabs: { id: DrawerTab; label: string; badge?: number | string }[] = [
    { id: "overview", label: "Visão geral" },
    {
      id: "checklist",
      label: "Checklist",
      badge: task && task.checklist_total > 0 ? `${task.checklist_completed}/${task.checklist_total}` : undefined,
    },
    { id: "attachments", label: "Anexos", badge: attachmentsQuery.data?.length || undefined },
    {
      id: "dependencies",
      label: "Dependências",
      badge: task && task.blocked_by_count + task.blocking_count > 0 ? task.blocked_by_count + task.blocking_count : undefined,
    },
    { id: "comments", label: "Comentários", badge: comments?.length || undefined },
    { id: "activities", label: "Atividades" },
  ];

  return (
    <AnimatePresence>
      {task && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/50 backdrop-blur-[2px]"
          />

          <motion.aside
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "spring", damping: 30, stiffness: 320 }}
            aria-label="Detalhes da tarefa"
            className="relative z-10 flex h-full w-full sm:max-w-xl flex-col border-l border-[var(--border-default)] bg-[var(--bg-surface)] shadow-[var(--shadow-lg)]"
          >
            {/* Header */}
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-5 py-4">
              <div className="flex flex-wrap items-center gap-2">
                {task.deadline_state !== "NO_DUE_DATE" && (
                  <DeadlineBadge state={task.deadline_state as DeadlineState} />
                )}
                <span className="inline-flex items-center gap-1 rounded-[var(--radius-xs)] bg-[var(--bg-surface-muted)] px-2 py-0.5 font-mono text-xs text-[var(--text-secondary)]">
                  <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                  Risco {task.risk_score}%
                </span>
                {task.is_blocked_by_dependencies && (
                  <span className="inline-flex items-center gap-1 rounded-[var(--radius-xs)] bg-[var(--state-overdue-bg)] px-2 py-0.5 text-xs font-medium text-[var(--state-overdue-fg)]">
                    <Lock className="h-3 w-3" aria-hidden="true" />
                    Bloqueada
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Fechar detalhes"
                className="rounded-[var(--radius-sm)] p-1.5 text-[var(--text-muted)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)] transition-colors cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Tabs */}
            <nav
              aria-label="Seções da tarefa"
              className="flex gap-1 overflow-x-auto border-b border-[var(--border-subtle)] px-4 pt-2"
            >
              {tabs.map((t) => {
                const active = tab === t.id;
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setTab(t.id)}
                    className={cn(
                      "inline-flex shrink-0 items-center gap-1.5 border-b-2 px-3 py-2 text-xs font-medium transition-colors cursor-pointer",
                      active
                        ? "border-[var(--accent-primary)] text-[var(--accent-primary)]"
                        : "border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]",
                    )}
                  >
                    {t.label}
                    {t.badge !== undefined && (
                      <span className="rounded-full bg-[var(--bg-surface-muted)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                        {t.badge}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>

            {/* Body */}
            <div className="flex-1 overflow-y-auto p-5">
              {tab === "overview" && (
                <form id="task-overview-form" onSubmit={handleSaveOverview} className="space-y-4">
                  <ApprovalBanner
                    task={task}
                    isManager={isAdmin}
                    requesterName={members?.find((m) => m.user_id === task.approval_requested_by)?.full_name}
                  />
                  <div>
                    <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                      Título
                    </label>
                    <input
                      type="text"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      disabled={!canWrite}
                      required
                      minLength={2}
                      className="h-10 w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm font-medium text-[var(--text-primary)] focus:border-[var(--border-focus)] focus:outline-none disabled:opacity-60"
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                      Descrição
                    </label>
                    <textarea
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      disabled={!canWrite}
                      rows={3}
                      placeholder="Contexto operacional, critérios de aceite..."
                      className="w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--border-focus)] focus:outline-none disabled:opacity-60"
                    />
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                        Status
                      </label>
                      <select
                        value={status}
                        onChange={(e) => setStatus(e.target.value as TaskStatus)}
                        disabled={!canWrite}
                        className={selectClass}
                      >
                        <option value="TODO">A fazer</option>
                        <option value="IN_PROGRESS">Em andamento</option>
                        <option value="IN_REVIEW">Em revisão</option>
                        <option value="BLOCKED">Bloqueada</option>
                        <option value="DONE">Concluída</option>
                      </select>
                    </div>

                    <div>
                      <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                        Prioridade
                      </label>
                      <select
                        value={priority}
                        onChange={(e) => setPriority(e.target.value as TaskPriority)}
                        disabled={!canWrite}
                        className={selectClass}
                      >
                        <option value="LOW">Baixa</option>
                        <option value="MEDIUM">Média</option>
                        <option value="HIGH">Alta</option>
                        <option value="URGENT">Urgente</option>
                      </select>
                    </div>
                  </div>

                  {isAdmin && task.is_blocked_by_dependencies && status === "DONE" && (
                    <label className="flex items-center gap-2 rounded-[var(--radius-sm)] border border-[var(--state-today-border)] bg-[var(--state-today-bg)] px-3 py-2 text-xs text-[var(--state-today-fg)] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={overrideBlocked}
                        onChange={(e) => setOverrideBlocked(e.target.checked)}
                      />
                      Concluir mesmo com dependências abertas (permissão de Admin/Owner)
                    </label>
                  )}

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                        Projeto
                      </label>
                      <select
                        value={projectId}
                        onChange={(e) => setProjectId(e.target.value)}
                        disabled={!canWrite}
                        className={selectClass}
                      >
                        <option value="">Sem projeto</option>
                        {projectsData?.items.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.name}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                        Equipe
                      </label>
                      <select
                        value={teamId}
                        onChange={(e) => setTeamId(e.target.value)}
                        disabled={!canWrite}
                        className={selectClass}
                      >
                        <option value="">Sem equipe</option>
                        {teamsData?.map((tm) => (
                          <option key={tm.id} value={tm.id}>
                            {tm.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                        Responsável principal
                      </label>
                      <select
                        value={assigneeId}
                        onChange={(e) => setAssigneeId(e.target.value)}
                        disabled={!canWrite}
                        className={selectClass}
                      >
                        <option value="">Sem responsável</option>
                        {members?.map((m) => (
                          <option key={m.user_id} value={m.user_id}>
                            {m.full_name}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                        Prazo (data e hora)
                      </label>
                      <input
                        type="datetime-local"
                        value={dueAt}
                        onChange={(e) => setDueAt(e.target.value)}
                        disabled={!canWrite}
                        className={selectClass}
                      />
                    </div>
                  </div>

                  {canWrite && (
                    <label className="flex min-h-10 items-start gap-2.5 text-sm text-[var(--text-secondary)] cursor-pointer">
                      <input
                        type="checkbox"
                        className="mt-0.5 h-4 w-4 accent-[var(--accent-primary)]"
                        checked={requiresApproval}
                        disabled={!isAdmin && Boolean(task.requires_approval)}
                        onChange={(e) => setRequiresApproval(e.target.checked)}
                      />
                      <span>
                        <span className="font-medium text-[var(--text-primary)]">Exige aprovação do gestor</span>
                        <span className="block text-xs text-[var(--text-muted)]">
                          Ao concluir, a tarefa vai para revisão até um gestor aprovar.
                        </span>
                      </span>
                    </label>
                  )}

                  {canWrite ? (
                    <RecurrencePicker
                      id="drawer-recurrence"
                      value={recurrence}
                      onChange={setRecurrence}
                      anchor={dueAt ? new Date(dueAt) : null}
                    />
                  ) : (
                    task.recurrence_label && (
                      <p className="text-xs text-[var(--text-secondary)]">🔁 {task.recurrence_label}</p>
                    )
                  )}

                  {/* Labels */}
                  <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-3">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                        <Tag className="h-3.5 w-3.5" aria-hidden="true" />
                        Etiquetas
                      </span>
                      {canWrite && (
                        <button
                          type="button"
                          onClick={() => setShowNewLabel((v) => !v)}
                          className="text-xs font-medium text-[var(--accent-primary)] hover:underline cursor-pointer"
                        >
                          {showNewLabel ? "Fechar" : "+ Nova etiqueta"}
                        </button>
                      )}
                    </div>

                    {showNewLabel && (
                      <div className="mb-2.5 flex items-center gap-2">
                        <input
                          type="color"
                          value={newLabelColor}
                          onChange={(e) => setNewLabelColor(e.target.value)}
                          className="h-8 w-8 shrink-0 cursor-pointer rounded border border-[var(--border-default)] bg-transparent"
                        />
                        <input
                          type="text"
                          value={newLabelName}
                          onChange={(e) => setNewLabelName(e.target.value)}
                          placeholder="Nome da etiqueta"
                          className="h-8 flex-1 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2.5 text-xs text-[var(--text-primary)]"
                        />
                        <Button
                          type="button"
                          size="sm"
                          onClick={handleCreateAndAssignLabel}
                          loading={createLabel.isPending}
                        >
                          Criar
                        </Button>
                      </div>
                    )}

                    <div className="flex flex-wrap gap-1.5">
                      {labelsData?.map((lbl) => {
                        const assigned = task.labels.some((tl) => tl.id === lbl.id);
                        return (
                          <button
                            key={lbl.id}
                            type="button"
                            disabled={!canWrite}
                            onClick={() => handleToggleLabel(lbl.id, assigned)}
                            className={cn(
                              "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer",
                              assigned
                                ? "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]"
                                : "border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] text-[var(--text-secondary)] hover:border-[var(--border-default)]",
                            )}
                          >
                            <span
                              className="h-2 w-2 rounded-full"
                              style={{ backgroundColor: lbl.color }}
                            />
                            {lbl.name}
                            {assigned && <Check className="h-3 w-3" />}
                          </button>
                        );
                      })}
                      {(!labelsData || labelsData.length === 0) && (
                        <span className="text-xs text-[var(--text-muted)]">
                          Nenhuma etiqueta cadastrada ainda.
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Participants */}
                  <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-3">
                    <span className="mb-2 inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      <Users className="h-3.5 w-3.5" aria-hidden="true" />
                      Participantes ({task.participants.length})
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {members?.map((m) => {
                        const selected = task.participants.some((p) => p.user_id === m.user_id);
                        return (
                          <button
                            key={m.user_id}
                            type="button"
                            disabled={!canWrite}
                            onClick={() => handleToggleParticipant(m.user_id)}
                            className={cn(
                              "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs transition-colors cursor-pointer",
                              selected
                                ? "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)] font-medium"
                                : "border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] text-[var(--text-secondary)]",
                            )}
                          >
                            {m.full_name}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {task.risk_factors.length > 0 && (
                    <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-3">
                      <p className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                        Fatores de risco ({task.risk_level})
                      </p>
                      <ul className="mt-1.5 space-y-1 text-xs text-[var(--text-secondary)]">
                        {task.risk_factors.map((factor) => (
                          <li key={factor}>• {factor}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </form>
              )}

              {tab === "checklist" && (
                <div className="space-y-4">
                  {task.checklist_total > 0 && (
                    <div>
                      <div className="mb-1.5 flex items-baseline justify-between text-xs text-[var(--text-secondary)]">
                        <span className="font-semibold uppercase tracking-wider text-[var(--text-muted)]">Progresso</span>
                        <span>
                          <strong className="font-mono text-sm text-[var(--text-primary)]">{task.progress_percent ?? 0}%</strong>
                          <span className="ml-1.5 font-mono">
                            {task.checklist_completed} de {task.checklist_total}
                          </span>
                        </span>
                      </div>
                      <ProgressBar value={task.progress_percent ?? 0} label="Progresso do checklist" />
                      {requiredOpen > 0 && (
                        <p className="mt-1.5 text-xs text-[var(--state-today-fg)]">
                          {requiredOpen === 1 ? "1 item obrigatório pendente" : `${requiredOpen} itens obrigatórios pendentes`}: a
                          tarefa só pode ser concluída depois.
                        </p>
                      )}
                    </div>
                  )}

                  {canWrite && (
                    <form onSubmit={handleAddChecklist} className="space-y-2">
                      <div className="flex gap-2">
                        <input
                          type="text"
                          value={newChecklistTitle}
                          onChange={(e) => setNewChecklistTitle(e.target.value)}
                          placeholder="Novo item do checklist..."
                          aria-label="Novo item do checklist"
                          className="h-9 min-w-0 flex-1 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)] focus:border-[var(--border-focus)] focus:outline-none"
                        />
                        <Button type="submit" size="sm" loading={addChecklist.isPending}>
                          <Plus className="h-4 w-4" />
                          Adicionar
                        </Button>
                      </div>
                      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-[var(--text-secondary)]">
                        <label className="flex cursor-pointer items-center gap-1.5">
                          <input
                            type="checkbox"
                            checked={newChecklistRequired}
                            onChange={(e) => setNewChecklistRequired(e.target.checked)}
                            className="accent-[var(--accent-primary)]"
                          />
                          Obrigatório para concluir a tarefa
                        </label>
                        <label className="flex items-center gap-1.5">
                          Data
                          <input
                            type="date"
                            value={newChecklistDate}
                            onChange={(e) => setNewChecklistDate(e.target.value)}
                            className="h-7 rounded-[var(--radius-xs)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-1.5 text-xs text-[var(--text-primary)]"
                          />
                        </label>
                      </div>
                    </form>
                  )}

                  <ul className="space-y-2">
                    {checklist?.map((item) => (
                      <li
                        key={item.id}
                        className="flex items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2"
                      >
                        <div className="flex min-w-0 flex-1 items-center gap-2.5">
                          <input
                            type="checkbox"
                            checked={item.is_completed}
                            disabled={!canWrite}
                            onChange={() =>
                              updateChecklist.mutate({
                                itemId: item.id,
                                payload: { is_completed: !item.is_completed },
                              })
                            }
                            className="h-4 w-4 cursor-pointer accent-[var(--accent-primary)]"
                          />
                          {editingItemId === item.id ? (
                            <input
                              type="text"
                              value={editingItemTitle}
                              onChange={(e) => setEditingItemTitle(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") {
                                  e.preventDefault();
                                  if (editingItemTitle.trim()) {
                                    updateChecklist.mutate({
                                      itemId: item.id,
                                      payload: { title: editingItemTitle.trim() },
                                    });
                                  }
                                  setEditingItemId(null);
                                } else if (e.key === "Escape") {
                                  setEditingItemId(null);
                                }
                              }}
                              autoFocus
                              className="flex-1 rounded border border-[var(--border-focus)] bg-transparent px-2 py-0.5 text-sm text-[var(--text-primary)] focus:outline-none"
                            />
                          ) : (
                            <span className="min-w-0">
                              <span
                                className={cn(
                                  "block truncate text-sm transition-colors duration-300",
                                  item.is_completed
                                    ? "line-through text-[var(--text-muted)]"
                                    : "text-[var(--text-primary)]",
                                )}
                              >
                                {item.title}
                              </span>
                              {(item.is_required || item.due_date) && (
                                <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                                  {item.is_required && (
                                    <span className="rounded bg-[var(--state-today-bg)] px-1.5 py-px font-semibold text-[var(--state-today-fg)]">
                                      Obrigatório
                                    </span>
                                  )}
                                  {item.due_date && (
                                    <span
                                      className={cn(
                                        "font-mono",
                                        !item.is_completed && item.due_date < todayIso
                                          ? "text-[var(--state-overdue-fg)]"
                                          : "text-[var(--text-muted)]",
                                      )}
                                    >
                                      {formatItemDate(item.due_date)}
                                    </span>
                                  )}
                                </span>
                              )}
                            </span>
                          )}
                        </div>
                        {canWrite && (
                          <div className="flex items-center gap-1">
                            <button
                              type="button"
                              aria-label={item.is_required ? "Tornar item opcional" : "Tornar item obrigatório"}
                              aria-pressed={Boolean(item.is_required)}
                              title={item.is_required ? "Obrigatório: clique para tornar opcional" : "Tornar obrigatório"}
                              onClick={() => updateChecklist.mutate({ itemId: item.id, payload: { is_required: !item.is_required } })}
                              className={cn(
                                "rounded p-1 hover:bg-[var(--bg-surface-muted)] cursor-pointer",
                                item.is_required ? "text-[var(--state-today-fg)]" : "text-[var(--text-muted)] hover:text-[var(--text-primary)]",
                              )}
                            >
                              <Asterisk className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              aria-label="Editar item"
                              onClick={() => {
                                setEditingItemId(item.id);
                                setEditingItemTitle(item.title);
                              }}
                              className="rounded p-1 text-[var(--text-muted)] hover:bg-[var(--bg-surface-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                            >
                              <Pencil className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              aria-label="Excluir item"
                              onClick={() => deleteChecklist.mutate(item.id)}
                              className="rounded p-1 text-[var(--text-muted)] hover:bg-[var(--state-overdue-bg)] hover:text-[var(--state-overdue-fg)] cursor-pointer"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        )}
                      </li>
                    ))}
                    {(!checklist || checklist.length === 0) && (
                      <li className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-subtle)] p-6 text-center text-xs text-[var(--text-muted)]">
                        <CheckSquare className="mx-auto mb-1.5 h-5 w-5 opacity-60" />
                        Nenhum item de checklist ainda.
                      </li>
                    )}
                  </ul>
                </div>
              )}

              {tab === "dependencies" && (
                <div className="space-y-5">
                  {canWrite && (
                    <form onSubmit={handleAddDependency} className="space-y-2">
                      <label className="block text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                        Esta tarefa depende de (pré-requisito):
                      </label>
                      <div className="flex gap-2">
                        <select
                          value={selectedDepTaskId}
                          onChange={(e) => setSelectedDepTaskId(e.target.value)}
                          className={selectClass}
                        >
                          <option value="">Selecione uma tarefa...</option>
                          {availableDepCandidates.map((cand) => (
                            <option key={cand.id} value={cand.id}>
                              {cand.title} ({cand.status})
                            </option>
                          ))}
                        </select>
                        <Button type="submit" size="sm" loading={addDependency.isPending} disabled={!selectedDepTaskId}>
                          Vincular
                        </Button>
                      </div>
                    </form>
                  )}

                  <div>
                    <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      <Lock className="h-3.5 w-3.5" />
                      Bloqueada por ({deps?.blocked_by.length ?? 0})
                    </h3>
                    <ul className="space-y-2">
                      {deps?.blocked_by.map((node) => (
                        <li
                          key={node.dependency_id}
                          className="flex items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm"
                        >
                          <div className="min-w-0">
                            <p className={cn("truncate font-medium", node.is_resolved && "line-through text-[var(--text-muted)]")}>
                              {node.title}
                            </p>
                            <span className="text-xs text-[var(--text-muted)]">
                              {node.is_resolved ? "Concluída" : `Pendente · ${node.status}`}
                            </span>
                          </div>
                          {canWrite && (
                            <button
                              type="button"
                              onClick={() => removeDependency.mutate(node.dependency_id)}
                              className="rounded p-1 text-[var(--text-muted)] hover:bg-[var(--state-overdue-bg)] hover:text-[var(--state-overdue-fg)] cursor-pointer"
                              aria-label="Remover dependência"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </li>
                      ))}
                      {(!deps?.blocked_by || deps.blocked_by.length === 0) && (
                        <li className="text-xs text-[var(--text-muted)]">Sem bloqueios de entrada.</li>
                      )}
                    </ul>
                  </div>

                  <div>
                    <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      <GitBranch className="h-3.5 w-3.5" />
                      Bloqueando ({deps?.blocking.length ?? 0})
                    </h3>
                    <ul className="space-y-2">
                      {deps?.blocking.map((node) => (
                        <li
                          key={node.dependency_id}
                          className="flex items-center justify-between rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)]/60 px-3 py-2 text-sm"
                        >
                          <span className="truncate font-medium text-[var(--text-primary)]">{node.title}</span>
                          <span className="text-xs text-[var(--text-muted)]">{node.status}</span>
                        </li>
                      ))}
                      {(!deps?.blocking || deps.blocking.length === 0) && (
                        <li className="text-xs text-[var(--text-muted)]">Não bloqueia nenhuma outra tarefa.</li>
                      )}
                    </ul>
                  </div>
                </div>
              )}

              {tab === "comments" && (
                <div className="space-y-4">
                  {canWrite && (
                    <form onSubmit={handleAddComment} className="space-y-2">
                      <textarea
                        value={newComment}
                        onChange={(e) => setNewComment(e.target.value)}
                        rows={2}
                        placeholder="Escreva um comentário..."
                        className="w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--border-focus)] focus:outline-none"
                      />
                      <div className="flex items-start justify-between gap-2">
                        <CommentFilePicker
                          files={commentFiles}
                          onChange={setCommentFiles}
                          onReject={(message) => toast({ type: "error", title: "Arquivo não adicionado", description: message })}
                          disabled={sendingFiles}
                        />
                        <Button
                          type="submit"
                          size="sm"
                          loading={addComment.isPending || sendingFiles}
                          disabled={!newComment.trim() && !commentFiles.length}
                        >
                          Comentar
                        </Button>
                      </div>
                    </form>
                  )}

                  <ul className="space-y-3">
                    {comments?.map((c) => {
                      const isAuthor = c.author_id === user?.id;
                      const canDelete = isAuthor || isAdmin;
                      return (
                        <li
                          key={c.id}
                          className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3"
                        >
                          <div className="mb-1 flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-[var(--text-primary)]">
                              {c.author_name ?? "Usuário"}
                            </span>
                            <div className="flex items-center gap-2">
                              <span className="text-[11px] text-[var(--text-muted)]">
                                {formatDateTime(c.created_at)}
                              </span>
                              {isAuthor && canWrite && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setEditingCommentId(c.id);
                                    setEditingCommentText(c.content);
                                  }}
                                  className="text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                                  aria-label="Editar comentário"
                                >
                                  <Pencil className="h-3 w-3" />
                                </button>
                              )}
                              {canDelete && canWrite && (
                                <button
                                  type="button"
                                  onClick={() => deleteComment.mutate(c.id)}
                                  className="text-[var(--text-muted)] hover:text-[var(--state-overdue-fg)] cursor-pointer"
                                  aria-label="Excluir comentário"
                                >
                                  <Trash2 className="h-3 w-3" />
                                </button>
                              )}
                            </div>
                          </div>

                          {editingCommentId === c.id ? (
                            <div className="space-y-2">
                              <textarea
                                value={editingCommentText}
                                onChange={(e) => setEditingCommentText(e.target.value)}
                                rows={2}
                                className="w-full rounded border border-[var(--border-focus)] bg-transparent p-2 text-sm text-[var(--text-primary)] focus:outline-none"
                              />
                              <div className="flex justify-end gap-1.5">
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => setEditingCommentId(null)}
                                >
                                  Cancelar
                                </Button>
                                <Button
                                  type="button"
                                  size="sm"
                                  onClick={() => {
                                    if (editingCommentText.trim()) {
                                      updateComment.mutate({
                                        commentId: c.id,
                                        content: editingCommentText.trim(),
                                      });
                                    }
                                    setEditingCommentId(null);
                                  }}
                                >
                                  Salvar
                                </Button>
                              </div>
                            </div>
                          ) : (
                            <p className="whitespace-pre-wrap text-sm text-[var(--text-secondary)]">
                              {c.content}
                            </p>
                          )}
                          <CommentFiles attachments={commentFilesById.get(c.id) ?? []} />

                        </li>
                      );
                    })}
                    {(!comments || comments.length === 0) && (
                      <li className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-subtle)] p-6 text-center text-xs text-[var(--text-muted)]">
                        <MessageSquare className="mx-auto mb-1.5 h-5 w-5 opacity-60" />
                        Nenhum comentário ainda.
                      </li>
                    )}
                  </ul>
                </div>
              )}

              {tab === "attachments" && task && <AttachmentsPanel owner={{ kind: "task", id: task.id }} canWrite={canWrite} />}

              {tab === "activities" && (
                <ul className="space-y-2.5">
                  {activities?.map((act) => (
                    <li
                      key={act.id}
                      className="flex items-start gap-2.5 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)]/40 px-3 py-2 text-xs"
                    >
                      <Activity className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--accent-primary)]" />
                      <div className="min-w-0 flex-1">
                        <p className="text-[var(--text-primary)]">
                          <span className="font-semibold">{act.actor_name ?? "Sistema"}</span>{" "}
                          {actionLabel(act.action)}
                        </p>
                        <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                          {formatDateTime(act.created_at)}
                        </p>
                      </div>
                    </li>
                  ))}
                  {(!activities || activities.length === 0) && (
                    <li className="p-6 text-center text-xs text-[var(--text-muted)]">
                      Nenhuma atividade registrada.
                    </li>
                  )}
                </ul>
              )}
            </div>

            {/* Footer (only on overview tab) */}
            {tab === "overview" && canWrite && (
              <div className="flex items-center gap-2 border-t border-[var(--border-subtle)] px-5 py-3.5">
                <Button
                  type="button"
                  variant="danger"
                  size="sm"
                  onClick={handleDelete}
                  loading={deleteTask.isPending}
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                  Excluir
                </Button>
                {isAdmin && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={handleSaveAsTemplate}
                    loading={saveAsTemplate.isPending}
                    aria-label="Salvar como modelo"
                    title="Salvar como modelo"
                  >
                    <LayoutTemplate className="h-4 w-4" aria-hidden="true" />
                    <span className="hidden sm:inline">Salvar como modelo</span>
                  </Button>
                )}

                <div className="ml-auto flex items-center gap-2">
                  <Button type="button" variant="ghost" size="sm" onClick={onClose}>
                    Fechar
                  </Button>
                  <Button
                    type="submit"
                    form="task-overview-form"
                    size="sm"
                    loading={updateTask.isPending}
                  >
                    Salvar alterações
                  </Button>
                </div>
              </div>
            )}
          </motion.aside>
        </div>
      )}
    </AnimatePresence>
  );
}
