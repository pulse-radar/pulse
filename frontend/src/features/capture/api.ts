import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiRequest } from "@/shared/lib/api-client";

export type CaptureSource = "GMAIL" | "DRIVE" | "MEETING" | "CALENDAR" | "CRONOGRAMA";

export interface CaptureEvent {
  source: CaptureSource;
  title: string | null;
  link: string | null;
  status: "QUEUED" | "CREATED" | "REVIEW" | "UPDATED" | "CANCELLED" | "SKIPPED" | "FAILED";
  tasks_created: number;
  task_id: string | null;
  import_job_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface CaptureStatus {
  google_available: boolean;
  realtime_drive_calendar: boolean;
  realtime_gmail: boolean;
  connected: boolean;
  google_email: string | null;
  google_status: "DISCONNECTED" | "ACTIVE" | "ERROR";
  google_error: string | null;
  mode: "AUTO" | "REVIEW";
  default_project_id: string | null;
  gmail_enabled: boolean;
  gmail_label: string;
  drive_enabled: boolean;
  drive_folder_id: string | null;
  drive_folder_name: string | null;
  meet_notes_enabled: boolean;
  calendar_enabled: boolean;
  calendar_id: string;
  calendar_keyword: string | null;
  cronograma_enabled: boolean;
  cronograma_file_id: string | null;
  cronograma_file_name: string | null;
  cronograma_horizon_days: number;
  cronograma_owner: string | null;
  meeting_webhook_active: boolean;
  meeting_webhook_created_at: string | null;
  meeting_webhook_url: string | null;
  last_sync_at: string | null;
  recent: CaptureEvent[];
}

export interface CaptureSettingsPayload {
  mode?: "AUTO" | "REVIEW";
  default_project_id?: string | null;
  clear_default_project?: boolean;
  gmail_enabled?: boolean;
  gmail_label?: string;
  drive_enabled?: boolean;
  drive_folder?: string;
  meet_notes_enabled?: boolean;
  calendar_enabled?: boolean;
  calendar_id?: string;
  calendar_keyword?: string;
  cronograma_enabled?: boolean;
  cronograma_file?: string;
  cronograma_horizon_days?: number;
}

const KEY = ["capture"];

export function useCaptureStatus() {
  return useQuery({ queryKey: KEY, queryFn: () => apiRequest<CaptureStatus>("/api/v1/capture") });
}

function useCaptureMutation<TVars>(fn: (vars: TVars) => Promise<CaptureStatus | void>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (data) => {
      if (data) qc.setQueryData(KEY, data);
      else void qc.invalidateQueries({ queryKey: KEY });
    },
  });
}

export const useConnectGoogle = () =>
  useMutation({ mutationFn: () => apiRequest<{ url: string }>("/api/v1/capture/google/connect", { method: "POST" }) });

export const useSaveCaptureSettings = () =>
  useCaptureMutation((payload: CaptureSettingsPayload) =>
    apiRequest<CaptureStatus>("/api/v1/capture/settings", { method: "PUT", body: JSON.stringify(payload) }),
  );

export const useSyncNow = () =>
  useCaptureMutation(() => apiRequest<CaptureStatus>("/api/v1/capture/sync", { method: "POST" }));

export const useDisconnectGoogle = () =>
  useCaptureMutation(() => apiRequest<void>("/api/v1/capture/google", { method: "DELETE" }));

export const useCreateMeetingLink = () =>
  useCaptureMutation(() => apiRequest<CaptureStatus>("/api/v1/capture/meetings/link", { method: "POST" }));

export const useRevokeMeetingLink = () =>
  useCaptureMutation(() => apiRequest<void>("/api/v1/capture/meetings/link", { method: "DELETE" }));
