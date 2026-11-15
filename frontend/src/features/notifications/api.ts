import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type {
  NotificationListResponse,
  NotificationPreference,
  OperationalDigest,
  TaskItem,
  TaskPriority,
  TaskStatus,
  WorkerStatus,
} from "@/features/tasks/types";
import { apiRequest } from "@/shared/lib/api-client";

export function useNotifications(filters: {
  type?: string;
  unread_only?: boolean;
  limit?: number;
  offset?: number;
} = {}) {
  const params = new URLSearchParams();
  if (filters.type) params.set("type", filters.type);
  if (filters.unread_only) params.set("unread_only", "true");
  params.set("limit", String(filters.limit ?? 30));
  params.set("offset", String(filters.offset ?? 0));

  return useQuery({
    queryKey: ["notifications", filters],
    queryFn: () => apiRequest<NotificationListResponse>(`/api/v1/notifications?${params.toString()}`),
    refetchInterval: 30000,
  });
}

export function useUnreadCount() {
  return useQuery({
    queryKey: ["notifications", "unread-count"],
    queryFn: () => apiRequest<{ unread_count: number }>("/api/v1/notifications/unread-count"),
    refetchInterval: 30000,
  });
}

export function useMarkNotificationRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (notificationId: string) =>
      apiRequest<void>(`/api/v1/notifications/${notificationId}/read`, { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

export function useMarkAllNotificationsRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiRequest<void>("/api/v1/notifications/read-all", { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

export function useNotificationPreferences() {
  return useQuery({
    queryKey: ["notifications", "preferences"],
    queryFn: () => apiRequest<NotificationPreference>("/api/v1/notifications/preferences"),
  });
}

export function useUpdateNotificationPreferences() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: Partial<NotificationPreference>) =>
      apiRequest<NotificationPreference>("/api/v1/notifications/preferences", {
        method: "PUT",
        body: JSON.stringify(payload),
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["notifications", "preferences"], updated);
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["calendar"] });
    },
  });
}

export function useCalendarEvents(filters: {
  start: string;
  end: string;
  project_id?: string;
  team_id?: string;
  assignee_id?: string;
  status?: TaskStatus | "";
  priority?: TaskPriority | "";
  include_overdue?: boolean;
}) {
  const params = new URLSearchParams();
  params.set("start", filters.start);
  params.set("end", filters.end);
  if (filters.project_id) params.set("project_id", filters.project_id);
  if (filters.team_id) params.set("team_id", filters.team_id);
  if (filters.assignee_id) params.set("assignee_id", filters.assignee_id);
  if (filters.status) params.set("status", filters.status);
  if (filters.priority) params.set("priority", filters.priority);
  if (filters.include_overdue !== undefined) {
    params.set("include_overdue", String(filters.include_overdue));
  }

  return useQuery({
    queryKey: ["calendar", "events", filters],
    queryFn: () => apiRequest<TaskItem[]>(`/api/v1/calendar/events?${params.toString()}`),
  });
}

export function useOperationalDigest(period: "daily" | "weekly") {
  return useQuery({
    queryKey: ["calendar", "digest", period],
    queryFn: () => apiRequest<OperationalDigest>(`/api/v1/calendar/digest?period=${period}`),
  });
}

export function useWorkerStatus(enabled = true) {
  return useQuery({
    queryKey: ["notifications", "worker-status"],
    queryFn: () => apiRequest<WorkerStatus>("/api/v1/notifications/worker-status"),
    enabled,
  });
}

