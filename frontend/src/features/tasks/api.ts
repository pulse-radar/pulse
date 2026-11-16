import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiRequest } from "@/shared/lib/api-client";

import type {
  ChecklistItem,
  LabelItem,
  OrganizationMember,
  ProjectItem,
  ProjectListResponse,
  TaskActivity,
  TaskComment,
  TaskCreatePayload,
  TaskDependenciesResponse,
  TaskItem,
  TaskListResponse,
  TaskMovePayload,
  TaskPriority,
  TaskStatus,
  TaskUpdatePayload,
} from "./types";

export interface TaskFilters {
  status?: TaskStatus | "";
  priority?: TaskPriority | "";
  project_id?: string;
  team_id?: string;
  label_id?: string;
  assignee_id?: string;
  search?: string;
  assigned_to_me?: boolean;
  limit?: number;
  offset?: number;
}

export function useTasks(filters: TaskFilters = {}) {
  const params = new URLSearchParams();
  if (filters.status) params.set("status", filters.status);
  if (filters.priority) params.set("priority", filters.priority);
  if (filters.project_id) params.set("project_id", filters.project_id);
  if (filters.team_id) params.set("team_id", filters.team_id);
  if (filters.label_id) params.set("label_id", filters.label_id);
  if (filters.assignee_id) params.set("assignee_id", filters.assignee_id);
  if (filters.search) params.set("search", filters.search);
  if (filters.assigned_to_me) params.set("assigned_to_me", "true");
  params.set("limit", String(filters.limit ?? 100));
  params.set("offset", String(filters.offset ?? 0));

  const qs = params.toString();
  return useQuery({
    queryKey: ["tasks", filters],
    queryFn: () => apiRequest<TaskListResponse>(`/api/v1/tasks?${qs}`),
  });
}

export function useTask(taskId: string | null) {
  return useQuery({
    queryKey: ["task", taskId],
    queryFn: () => apiRequest<TaskItem>(`/api/v1/tasks/${taskId}`),
    enabled: Boolean(taskId),
  });
}

export function useCreateTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: TaskCreatePayload) =>
      apiRequest<TaskItem>("/api/v1/tasks", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

export function useUpdateTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, payload }: { taskId: string; payload: TaskUpdatePayload }) =>
      apiRequest<TaskItem>(`/api/v1/tasks/${taskId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["task", updated.id], updated);
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", updated.id, "activities"] });
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

/** Same reordering the server does: remove from the old column, insert at `position`, renumber both. */
export function applyMove(items: TaskItem[], taskId: string, status: TaskStatus, position: number): TaskItem[] {
  const moving = items.find((t) => t.id === taskId);
  if (!moving) return items;
  const byPos = (a: TaskItem, b: TaskItem) => a.position - b.position;
  const target = items.filter((t) => t.status === status && t.id !== taskId).sort(byPos);
  const idx = Math.max(0, Math.min(position, target.length));
  const moved = { ...moving, status, version: moving.version + 1 };
  target.splice(idx, 0, moved);
  const updated = new Map<string, TaskItem>();
  target.forEach((t, i) => updated.set(t.id, { ...t, position: i }));
  if (moving.status !== status) {
    items
      .filter((t) => t.status === moving.status && t.id !== taskId)
      .sort(byPos)
      .forEach((t, i) => updated.set(t.id, { ...t, position: i }));
  }
  return items.map((t) => updated.get(t.id) ?? t);
}

export function useMoveTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, payload }: { taskId: string; payload: TaskMovePayload }) =>
      apiRequest<TaskItem>(`/api/v1/tasks/${taskId}/move`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onMutate: async ({ taskId, payload }) => {
      await queryClient.cancelQueries({ queryKey: ["tasks"] });
      const previousQueries = queryClient.getQueriesData<TaskListResponse>({
        queryKey: ["tasks"],
      });

      queryClient.setQueriesData<TaskListResponse>({ queryKey: ["tasks"] }, (old) => {
        if (!old?.items) return old;
        return { ...old, items: applyMove(old.items, taskId, payload.status, payload.position) };
      });

      return { previousQueries };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousQueries) {
        for (const [key, data] of context.previousQueries) {
          queryClient.setQueryData(key, data);
        }
      }
    },
    onSettled: (_data, _err, vars) => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", vars.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["task", vars.taskId, "activities"] });
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

export function useSetTaskParticipants() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, participantIds }: { taskId: string; participantIds: string[] }) =>
      apiRequest<TaskItem>(`/api/v1/tasks/${taskId}/participants`, {
        method: "PUT",
        body: JSON.stringify({ participant_ids: participantIds }),
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["task", updated.id], updated);
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", updated.id, "activities"] });
    },
  });
}

export function useDeleteTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (taskId: string) =>
      apiRequest<void>(`/api/v1/tasks/${taskId}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

// --- Projects ---

export function useProjects() {
  return useQuery({
    queryKey: ["projects"],
    queryFn: () => apiRequest<ProjectListResponse>("/api/v1/projects?limit=100"),
  });
}

export function useProject(projectId: string | undefined) {
  return useQuery({
    queryKey: ["projects", projectId],
    queryFn: () => apiRequest<ProjectItem>(`/api/v1/projects/${projectId}`),
    enabled: Boolean(projectId),
  });
}

export function useCreateProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      name: string;
      description?: string;
      color?: string;
      team_ids?: string[];
    }) =>
      apiRequest<ProjectItem>("/api/v1/projects", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

export function useUpdateProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      projectId,
      payload,
    }: {
      projectId: string;
      payload: {
        name?: string;
        description?: string | null;
        color?: string;
        status?: string;
        team_ids?: string[];
      };
    }) =>
      apiRequest<ProjectItem>(`/api/v1/projects/${projectId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["projects", updated.id], updated);
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

export function useOrganizationMembers() {
  return useQuery({
    queryKey: ["organization", "members"],
    queryFn: () => apiRequest<OrganizationMember[]>("/api/v1/organizations/members"),
  });
}

// --- Labels ---

export function useLabels() {
  return useQuery({
    queryKey: ["labels"],
    queryFn: () => apiRequest<LabelItem[]>("/api/v1/labels"),
  });
}

export function useCreateLabel() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { name: string; color: string; description?: string }) =>
      apiRequest<LabelItem>("/api/v1/labels", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["labels"] });
    },
  });
}

export function useAssignLabel() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, labelId }: { taskId: string; labelId: string }) =>
      apiRequest<void>(`/api/v1/tasks/${taskId}/labels/${labelId}`, {
        method: "POST",
      }),
    onSuccess: (_d, vars) => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", vars.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["task", vars.taskId, "activities"] });
    },
  });
}

export function useRemoveLabel() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, labelId }: { taskId: string; labelId: string }) =>
      apiRequest<void>(`/api/v1/tasks/${taskId}/labels/${labelId}`, {
        method: "DELETE",
      }),
    onSuccess: (_d, vars) => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", vars.taskId] });
      void queryClient.invalidateQueries({ queryKey: ["task", vars.taskId, "activities"] });
    },
  });
}

// --- Checklist ---

export function useChecklist(taskId: string | null) {
  return useQuery({
    queryKey: ["task", taskId, "checklist"],
    queryFn: () => apiRequest<ChecklistItem[]>(`/api/v1/tasks/${taskId}/checklist`),
    enabled: Boolean(taskId),
  });
}

export function useAddChecklistItem(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { title: string; assignee_id?: string | null; due_date?: string | null; is_required?: boolean }) =>
      apiRequest<ChecklistItem>(`/api/v1/tasks/${taskId}/checklist`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "checklist"] });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "activities"] });
    },
  });
}

export function useUpdateChecklistItem(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      itemId,
      payload,
    }: {
      itemId: string;
      payload: {
        title?: string;
        is_completed?: boolean;
        assignee_id?: string | null;
        clear_assignee?: boolean;
        due_date?: string | null;
        clear_due_date?: boolean;
        is_required?: boolean;
      };
    }) =>
      apiRequest<ChecklistItem>(`/api/v1/tasks/${taskId}/checklist/${itemId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    // Optimistic: the checkbox and the progress bar react immediately; rollback on error.
    onMutate: async ({ itemId, payload }) => {
      await queryClient.cancelQueries({ queryKey: ["task", taskId, "checklist"] });
      const prevList = queryClient.getQueryData<ChecklistItem[]>(["task", taskId, "checklist"]);
      const prevTask = queryClient.getQueryData<TaskItem>(["task", taskId]);
      if (prevList) {
        const next = prevList.map((i) => (i.id === itemId ? { ...i, ...payload, is_completed: payload.is_completed ?? i.is_completed } : i));
        queryClient.setQueryData(["task", taskId, "checklist"], next);
        if (prevTask && payload.is_completed !== undefined) {
          const done = next.filter((i) => i.is_completed).length;
          queryClient.setQueryData<TaskItem>(["task", taskId], {
            ...prevTask,
            checklist_completed: done,
            progress_percent: next.length ? Math.round((100 * done) / next.length) : null,
          });
        }
      }
      return { prevList, prevTask };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.prevList) queryClient.setQueryData(["task", taskId, "checklist"], ctx.prevList);
      if (ctx?.prevTask) queryClient.setQueryData(["task", taskId], ctx.prevTask);
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "checklist"] });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "activities"] });
    },
  });
}

export function useDeleteChecklistItem(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (itemId: string) =>
      apiRequest<void>(`/api/v1/tasks/${taskId}/checklist/${itemId}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "checklist"] });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "activities"] });
    },
  });
}

// --- Dependencies ---

export function useDependencies(taskId: string | null) {
  return useQuery({
    queryKey: ["task", taskId, "dependencies"],
    queryFn: () => apiRequest<TaskDependenciesResponse>(`/api/v1/tasks/${taskId}/dependencies`),
    enabled: Boolean(taskId),
  });
}

export function useAddDependency(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (dependsOnTaskId: string) =>
      apiRequest<TaskDependenciesResponse>(`/api/v1/tasks/${taskId}/dependencies`, {
        method: "POST",
        body: JSON.stringify({ depends_on_task_id: dependsOnTaskId }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "dependencies"] });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "activities"] });
    },
  });
}

export function useRemoveDependency(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (dependencyId: string) =>
      apiRequest<void>(`/api/v1/tasks/${taskId}/dependencies/${dependencyId}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "dependencies"] });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "activities"] });
    },
  });
}

// --- Comments & Activities ---

export function useComments(taskId: string | null) {
  return useQuery({
    queryKey: ["task", taskId, "comments"],
    queryFn: () => apiRequest<TaskComment[]>(`/api/v1/tasks/${taskId}/comments`),
    enabled: Boolean(taskId),
  });
}

export function useAddComment(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (content: string) =>
      apiRequest<TaskComment>(`/api/v1/tasks/${taskId}/comments`, {
        method: "POST",
        body: JSON.stringify({ content }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "comments"] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "activities"] });
    },
  });
}

export function useUpdateComment(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ commentId, content }: { commentId: string; content: string }) =>
      apiRequest<TaskComment>(`/api/v1/tasks/${taskId}/comments/${commentId}`, {
        method: "PATCH",
        body: JSON.stringify({ content }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "comments"] });
    },
  });
}

export function useDeleteComment(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (commentId: string) =>
      apiRequest<void>(`/api/v1/tasks/${taskId}/comments/${commentId}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["task", taskId, "comments"] });
    },
  });
}

export function useTaskActivities(taskId: string | null) {
  return useQuery({
    queryKey: ["task", taskId, "activities"],
    queryFn: () => apiRequest<TaskActivity[]>(`/api/v1/tasks/${taskId}/activities`),
    enabled: Boolean(taskId),
  });
}
