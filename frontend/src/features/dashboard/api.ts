import { useQuery } from "@tanstack/react-query";

import type { TaskItem, TaskStatus } from "@/features/tasks/types";
import { apiRequest } from "@/shared/lib/api-client";

export interface DashboardCounts {
  today: number;
  overdue: number;
  tomorrow: number;
  next_7_days: number;
  at_risk: number;
  total_open: number;
  completed_total: number;
  in_progress?: number;
  blocked?: number;
  completed_today?: number;
}

export interface StatusDistributionItem {
  status: TaskStatus;
  count: number;
}

export interface ProjectHealthSummary {
  id: string;
  name: string;
  color: string;
  status: string;
  due_at: string | null;
  open_tasks: number;
  overdue_tasks: number;
}

export interface ActivityItem {
  id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  actor_name: string | null;
  metadata_json: Record<string, unknown> | null;
  created_at: string;
}

export interface DashboardSummary {
  counts: DashboardCounts;
  overdue_tasks: TaskItem[];
  today_tasks: TaskItem[];
  upcoming_tasks: TaskItem[];
  priority_tasks: TaskItem[];
  status_distribution: StatusDistributionItem[];
  projects_summary: ProjectHealthSummary[];
  recent_activities: ActivityItem[];
}

export function useDashboardSummary() {
  return useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: () => apiRequest<DashboardSummary>("/api/v1/dashboard/summary"),
  });
}

