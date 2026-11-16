import type { DeadlineState } from "@/shared/ui/Badge";

export type TaskStatus =
  | "TODO"
  | "IN_PROGRESS"
  | "IN_REVIEW"
  | "BLOCKED"
  | "DONE"
  | "CANCELLED";
export type TaskPriority = "LOW" | "MEDIUM" | "HIGH" | "URGENT";
export type RiskLevel = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface TaskProjectSummary {
  id: string;
  name: string;
  color: string;
}

export interface TaskAssigneeSummary {
  id: string;
  full_name: string;
  email: string;
}

export interface TaskParticipantSummary {
  user_id: string;
  full_name: string;
  email: string;
  role: string;
}

export interface LabelItem {
  id: string;
  organization_id: string;
  name: string;
  color: string;
  description: string | null;
  created_at: string;
}

export interface TaskItem {
  id: string;
  organization_id: string;
  project_id: string | null;
  team_id: string | null;
  title: string;
  description: string | null;
  status: TaskStatus;
  priority: TaskPriority;
  position: number;
  version: number;
  start_at: string | null;
  due_at: string | null;
  due_has_time: boolean;
  completed_at: string | null;
  created_by: string | null;
  recurrence?: string | null;
  recurrence_label?: string | null;
  requires_approval?: boolean;
  /** PENDING (waiting for a manager) | APPROVED | REJECTED (sent back) */
  approval_status?: "PENDING" | "APPROVED" | "REJECTED" | null;
  approval_note?: string | null;
  approval_requested_by?: string | null;
  approval_requested_at?: string | null;
  approval_decided_by?: string | null;
  approval_decided_at?: string | null;
  created_at: string;
  updated_at: string;
  deadline_state: DeadlineState | "NO_DUE_DATE";
  seconds_remaining: number | null;
  overdue_seconds: number | null;
  days_until_due: number | null;
  risk_score: number;
  risk_level: RiskLevel;
  risk_factors: string[];
  risk_reasons: string[];
  project: TaskProjectSummary | null;
  assignee: TaskAssigneeSummary | null;
  participants: TaskParticipantSummary[];
  labels: LabelItem[];
  checklist_total: number;
  checklist_completed: number;
  /** completed / total checklist items; null when the task has no checklist */
  progress_percent?: number | null;
  blocked_by_count: number;
  blocking_count: number;
  is_blocked_by_dependencies: boolean;
}

export interface TaskListResponse {
  items: TaskItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface ProjectTeamSummary {
  id: string;
  name: string;
}

export interface ProjectIndicators {
  total_tasks: number;
  completed_tasks: number;
  open_tasks: number;
  overdue_tasks: number;
  at_risk_tasks: number;
  progress_percent: number;
}

export interface ProjectItem {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
  status: string;
  color: string;
  start_at: string | null;
  due_at: string | null;
  created_at: string;
  updated_at: string;
  indicators: ProjectIndicators | null;
  teams: ProjectTeamSummary[];
}

export interface ProjectListResponse {
  items: ProjectItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface OrganizationMember {
  user_id: string;
  full_name: string;
  email: string;
  role: string;
  avatar_url: string | null;
  phone?: string | null;
  department?: string | null;
  whatsapp?: string | null;
  whatsapp_status?: "none" | "pending" | "confirmed";
}

export interface TaskCreatePayload {
  title: string;
  description?: string | null;
  project_id?: string | null;
  team_id?: string | null;
  status?: TaskStatus;
  priority?: TaskPriority;
  start_at?: string | null;
  due_at?: string | null;
  due_has_time?: boolean;
  assignee_id?: string | null;
  label_ids?: string[];
  recurrence?: string | null;
  requires_approval?: boolean;
}

export interface TaskUpdatePayload {
  title?: string;
  description?: string | null;
  project_id?: string | null;
  team_id?: string | null;
  status?: TaskStatus;
  priority?: TaskPriority;
  start_at?: string | null;
  due_at?: string | null;
  due_has_time?: boolean;
  assignee_id?: string | null;
  clear_due_at?: boolean;
  clear_project?: boolean;
  clear_team?: boolean;
  clear_assignee?: boolean;
  recurrence?: string | null;
  clear_recurrence?: boolean;
  requires_approval?: boolean;
  expected_version?: number;
  override_blocked?: boolean;
}

export interface TaskMovePayload {
  status: TaskStatus;
  position: number;
  expected_version?: number;
  override_blocked?: boolean;
}

export interface ChecklistItem {
  id: string;
  task_id: string;
  title: string;
  is_completed: boolean;
  position: number;
  assignee_id: string | null;
  completed_at: string | null;
  due_date?: string | null;
  is_required?: boolean;
  created_at: string;
}

export interface TaskDependencyNode {
  dependency_id: string;
  task_id: string;
  title: string;
  status: TaskStatus;
  deadline_state: DeadlineState | "NO_DUE_DATE";
  is_resolved: boolean;
}

export interface TaskDependenciesResponse {
  blocked_by: TaskDependencyNode[];
  blocking: TaskDependencyNode[];
}

export interface TaskComment {
  id: string;
  task_id: string;
  author_id: string | null;
  author_name: string | null;
  content: string;
  created_at: string;
  updated_at: string;
}

export interface TaskActivity {
  id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  actor_id: string | null;
  actor_name: string | null;
  metadata_json: Record<string, unknown> | null;
  created_at: string;
}

export interface TeamMember {
  user_id: string;
  full_name: string;
  email: string;
  role: string;
  avatar_url: string | null;
}

export interface TeamItem {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
  members: TeamMember[];
}

export interface InvitationItem {
  id: string;
  organization_id: string;
  email: string;
  role: string;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  created_at: string;
  status: "PENDING" | "ACCEPTED" | "REVOKED" | "EXPIRED";
  invite_token: string | null;
}

export interface InvitationInfo {
  organization_name: string;
  email: string;
  role: string;
  expires_at: string;
  status: string;
}

export interface NotificationItem {
  id: string;
  organization_id: string;
  user_id: string;
  type: string;
  title: string;
  message: string;
  entity_type: string | null;
  entity_id: string | null;
  is_read: boolean;
  read_at: string | null;
  metadata_json: Record<string, unknown> | null;
  created_at: string;
}

export interface NotificationListResponse {
  items: NotificationItem[];
  total: number;
  unread_count: number;
  limit: number;
  offset: number;
}

export interface NotificationPreference {
  id: string;
  organization_id: string;
  user_id: string;
  timezone: string;
  preferred_hour: number;
  preferred_minute: number;
  offsets_days: number[];
  notify_assigned: boolean;
  notify_participating: boolean;
  notify_project_watched: boolean;
  in_app_enabled: boolean;
  whatsapp_enabled: boolean;
  email_enabled: boolean;
  digest_daily_enabled: boolean;
  digest_weekly_enabled: boolean;
}

export interface OperationalDigest {
  period: "daily" | "weekly";
  timezone: string;
  generated_at: string;
  due_today: TaskItem[];
  overdue: TaskItem[];
  upcoming: TaskItem[];
  critical_risk: TaskItem[];
  projects_at_risk: ProjectItem[];
}

export interface WorkerStatus {
  pending_reminders: number;
  failed_reminders: number;
  sent_reminders: number;
  pending_outbox: number;
  failed_outbox: number;
  pending_deliveries: number;
  failed_deliveries: number;
}
