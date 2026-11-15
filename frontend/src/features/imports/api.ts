import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { env } from "@/shared/config/env";
import { ApiClientError, apiRequest } from "@/shared/lib/api-client";

import type {
  AnalyzePayload,
  BulkAction,
  ConfirmResponse,
  ImportCapabilities,
  ImportItemsResponse,
  ImportJob,
  ItemUpdatePayload,
} from "./types";
import { isPollingStatus } from "./logic";

const BASE = "/api/v1/imports";

export const importKeys = {
  all: ["imports"] as const,
  capabilities: ["imports", "capabilities"] as const,
  history: ["imports", "history"] as const,
  job: (id: string) => ["imports", "job", id] as const,
  items: (id: string) => ["imports", "items", id] as const,
};

export function useImportCapabilities() {
  return useQuery({
    queryKey: importKeys.capabilities,
    queryFn: () => apiRequest<ImportCapabilities>(`${BASE}/capabilities`),
    staleTime: 5 * 60_000,
  });
}

export function useImportHistory() {
  return useQuery({
    queryKey: importKeys.history,
    queryFn: () => apiRequest<{ items: ImportJob[] }>(`${BASE}?limit=8`),
  });
}

/** Polls while the worker is processing; stops automatically on any stable state. */
export function useImportJob(jobId: string | undefined) {
  return useQuery({
    queryKey: importKeys.job(jobId ?? "none"),
    queryFn: () => apiRequest<ImportJob>(`${BASE}/${jobId}`),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && isPollingStatus(status) ? 1500 : false;
    },
    retry: (count, error) => !(error instanceof ApiClientError && error.status === 404) && count < 3,
  });
}

export function useImportItems(jobId: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: importKeys.items(jobId ?? "none"),
    queryFn: () => apiRequest<ImportItemsResponse>(`${BASE}/${jobId}/items`),
    enabled: Boolean(jobId) && enabled,
  });
}

/**
 * Multipart upload through XMLHttpRequest so the UI can show real upload progress
 * (fetch has no upload progress events). Cookies are sent; a 401 triggers one refresh.
 */
export function uploadImportFile(
  file: File,
  defaultProjectId: string | null,
  onProgress: (pct: number) => void,
  retried = false,
): Promise<ImportJob> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file);
    if (defaultProjectId) form.append("default_project_id", defaultProjectId);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${env.apiUrl}${BASE}`);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onerror = () =>
      reject(new ApiClientError("NETWORK_ERROR", "Falha de conexão durante o envio. Tente novamente.", 0));
    xhr.onload = async () => {
      let payload: { code?: string; message?: string } | null = null;
      try {
        payload = JSON.parse(xhr.responseText);
      } catch {
        payload = null;
      }
      if (xhr.status === 401 && !retried) {
        const refreshed = await fetch(`${env.apiUrl}/api/v1/auth/refresh`, {
          method: "POST",
          credentials: "include",
        }).then((r) => r.ok, () => false);
        if (refreshed) {
          uploadImportFile(file, defaultProjectId, onProgress, true).then(resolve, reject);
          return;
        }
        window.dispatchEvent(new CustomEvent("pulse:unauthorized"));
      }
      if (xhr.status >= 200 && xhr.status < 300 && payload) {
        resolve(payload as unknown as ImportJob);
      } else {
        reject(
          new ApiClientError(
            payload?.code ?? "HTTP_ERROR",
            payload?.message ?? "Não foi possível enviar o arquivo.",
            xhr.status,
          ),
        );
      }
    };
    xhr.send(form);
  });
}

export function useCreateTextImport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { text: string; default_project_id?: string | null }) =>
      apiRequest<ImportJob>(`${BASE}/text`, { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: (job) => {
      qc.setQueryData(importKeys.job(job.id), job);
      void qc.invalidateQueries({ queryKey: importKeys.history });
    },
  });
}

export function useAnalyzeImport(jobId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: AnalyzePayload) =>
      apiRequest<ImportJob>(`${BASE}/${jobId}/analyze`, { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: (job) => {
      qc.setQueryData(importKeys.job(jobId), job);
      qc.removeQueries({ queryKey: importKeys.items(jobId) });
    },
  });
}

export function useUpdateImportItem(jobId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ itemId, payload }: { itemId: string; payload: ItemUpdatePayload }) =>
      apiRequest<ImportItemsResponse>(`${BASE}/${jobId}/items/${itemId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: (data) => {
      qc.setQueryData(importKeys.items(jobId), data);
      void qc.invalidateQueries({ queryKey: importKeys.job(jobId) });
    },
  });
}

export function useBulkImportAction(jobId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { action: BulkAction; project_id?: string | null }) =>
      apiRequest<ImportItemsResponse>(`${BASE}/${jobId}/items/bulk`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (data) => {
      qc.setQueryData(importKeys.items(jobId), data);
      void qc.invalidateQueries({ queryKey: importKeys.job(jobId) });
    },
  });
}

export function useConfirmImport(jobId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (idempotencyKey: string) =>
      apiRequest<ConfirmResponse>(`${BASE}/${jobId}/confirm`, {
        method: "POST",
        body: JSON.stringify({ idempotency_key: idempotencyKey }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: importKeys.job(jobId) });
      void qc.invalidateQueries({ queryKey: importKeys.items(jobId) });
      void qc.invalidateQueries({ queryKey: importKeys.history });
      // New tasks must show up everywhere.
      void qc.invalidateQueries({ queryKey: ["tasks"] });
      void qc.invalidateQueries({ queryKey: ["projects"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["calendar"] });
      void qc.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

export function useCancelImport(jobId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiRequest<ImportJob>(`${BASE}/${jobId}/cancel`, { method: "POST" }),
    onSuccess: (job) => {
      qc.setQueryData(importKeys.job(jobId), job);
      void qc.invalidateQueries({ queryKey: importKeys.history });
    },
  });
}
