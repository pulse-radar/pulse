import type { TaskPriority, TaskStatus } from "@/features/tasks/types";

export type ImportSourceType = "XLSX" | "CSV" | "PDF" | "TEXT" | "GMAIL" | "DRIVE" | "MEETING";

/** Jobs created by automatic capture (Perfil → Captura automática). */
export const CAPTURE_SOURCE_LABEL: Partial<Record<ImportSourceType, string>> = {
  GMAIL: "Gmail",
  DRIVE: "Google Drive",
  MEETING: "Reunião",
};

export type ImportStatus =
  | "UPLOADED"
  | "CONFIGURATION_REQUIRED"
  | "PROCESSING"
  | "REVIEW_REQUIRED"
  | "READY_TO_IMPORT"
  | "IMPORTING"
  | "COMPLETED"
  | "COMPLETED_WITH_ERRORS"
  | "FAILED"
  | "CANCELLED";

export type FieldSource = "EXTRACTED" | "INFERRED" | "SUGGESTED" | "AMBIGUOUS" | "MISSING" | "USER";

export type PulseField =
  | "title"
  | "description"
  | "project"
  | "assignee"
  | "priority"
  | "status"
  | "start_date"
  | "due_date"
  | "due_time"
  | "checklist"
  | "labels"
  | "notes";

export type DateFormat = "DMY" | "MDY" | "YMD";

export interface SheetPreview {
  name: string;
  row_count: number;
  header_row: number;
  headers: string[];
  sample_rows: string[][];
  top_rows: string[][];
  suggested_mapping: Record<string, PulseField | null>;
}

export interface ImportJob {
  id: string;
  source_type: ImportSourceType;
  status: ImportStatus;
  original_filename: string | null;
  file_size_bytes: number | null;
  default_project_id: string | null;
  reference_date: string;
  timezone: string;
  interpreter: string | null;
  uses_external_ai: boolean;
  sheets: SheetPreview[];
  encoding: string | null;
  delimiter: string | null;
  page_count: number | null;
  options: Record<string, unknown> | null;
  warnings: string[];
  error_code: string | null;
  error_message: string | null;
  attempts: number;
  result: {
    created: number;
    skipped: number;
    failed: number;
    dependencies_created: number;
    dependencies_failed: number;
  } | null;
  reused: boolean;
  created_at: string;
  updated_at: string;
  analyzed_at: string | null;
  completed_at: string | null;
}

export interface ImportItemData {
  title: string | null;
  description: string | null;
  project_id: string | null;
  assignee_id: string | null;
  priority: TaskPriority;
  status: TaskStatus;
  start_date: string | null;
  start_time: string | null;
  due_date: string | null;
  due_time: string | null;
  checklist: string[];
  label_ids: string[];
  depends_on: number[];
}

export interface FieldProvenance {
  source: FieldSource;
  evidence: string | null;
  note: string | null;
  alternatives: string[];
}

export interface ImportWarning {
  code: string;
  severity: "error" | "warning" | "info";
  field: string | null;
  message: string;
}

export interface MemberCandidate {
  user_id: string;
  full_name: string;
  email: string;
  match: "EXACT" | "PARTIAL";
}

export interface ProjectCandidate {
  id: string;
  name: string;
  match: "EXACT" | "PARTIAL";
}

export interface DuplicateCandidate {
  task_id: string | null;
  position: number | null;
  title: string;
  due_at: string | null;
  project_name: string | null;
  score: number;
  reasons: string[];
}

export interface ImportMentions {
  assignee_mention: string | null;
  participant_mentions: string[];
  project_mention: string | null;
  label_suggestions: string[];
  dependency_mentions: string[];
  assignee_candidates: MemberCandidate[];
  project_candidates: ProjectCandidate[];
  dependency_candidates: { position: number; title: string }[];
  notes: string[];
}

export type DuplicateDecision = "IMPORT_ANYWAY" | "DISCARD";
export type ItemResultStatus = "PENDING" | "CREATED" | "SKIPPED" | "FAILED";

export interface ImportItem {
  id: string;
  position: number;
  selected: boolean;
  data: ImportItemData;
  provenance: Record<string, FieldProvenance>;
  mentions: ImportMentions;
  warnings: ImportWarning[];
  duplicates: DuplicateCandidate[];
  duplicate_decision: DuplicateDecision | null;
  source_ref: string | null;
  raw_excerpt: string | null;
  result_status: ItemResultStatus;
  created_task_id: string | null;
  result_error: string | null;
}

export interface ImportSummary {
  total: number;
  selected: number;
  complete: number;
  with_warnings: number;
  with_errors: number;
  can_confirm: boolean;
}

export interface ImportItemsResponse {
  items: ImportItem[];
  summary: ImportSummary;
}

export interface ImportCapabilities {
  formats: { type: ImportSourceType; extensions: string[]; label: string }[];
  max_file_mb: number;
  max_text_chars: number;
  max_rows: number;
  max_items: number;
  max_pdf_pages: number;
  interpreter: string;
  uses_external_ai: boolean;
  ai_provider: string | null;
  ai_model: string | null;
  pulse_fields: { key: PulseField; label: string }[];
  retention: { file_hours: number; data_days: number; history_days: number };
}

export interface AnalyzePayload {
  sheet_name?: string | null;
  header_row?: number | null;
  column_mapping: Record<string, PulseField | null>;
  header_overrides?: Record<string, string>;
  delimiter?: "," | ";" | "\t" | "|" | null;
  date_format: DateFormat;
  default_project_id?: string | null;
  clear_default_project?: boolean;
}

export interface ItemUpdatePayload {
  data?: ImportItemData;
  selected?: boolean;
  duplicate_decision?: DuplicateDecision;
  clear_duplicate_decision?: boolean;
  confirm_fields?: string[];
}

export type BulkAction =
  | "select_all"
  | "deselect_all"
  | "select_valid"
  | "confirm_exact_assignees"
  | "confirm_exact_projects"
  | "set_project";

export interface ConfirmResponse {
  job_id: string;
  status: ImportStatus;
  created: number;
  skipped: number;
  failed: number;
  dependencies_created: number;
  dependencies_failed: number;
  items: {
    item_id: string;
    position: number;
    title: string | null;
    result_status: ItemResultStatus;
    created_task_id: string | null;
    error: string | null;
  }[];
  replayed: boolean;
}
