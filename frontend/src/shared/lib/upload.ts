import { env } from "@/shared/config/env";
import { ApiClientError } from "@/shared/lib/api-client";

export interface UploadHandle<T> {
  promise: Promise<T>;
  /** Abort the transfer (the promise rejects with code "UPLOAD_CANCELLED"). */
  cancel: () => void;
}

/**
 * Multipart upload through XMLHttpRequest so the UI can show real progress (fetch has
 * no upload progress events). Cookies are sent; a 401 triggers one session refresh.
 */
export function uploadForm<T>(path: string, buildForm: () => FormData, onProgress: (pct: number) => void): UploadHandle<T> {
  let current: XMLHttpRequest | null = null;
  let cancelled = false;

  const attempt = (retried: boolean): Promise<T> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      current = xhr;
      xhr.open("POST", `${env.apiUrl}${path}`);
      xhr.withCredentials = true;
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
      };
      xhr.onabort = () => reject(new ApiClientError("UPLOAD_CANCELLED", "Envio cancelado.", 0));
      xhr.onerror = () =>
        reject(new ApiClientError("NETWORK_ERROR", "Falha de conexão durante o envio. Tente novamente.", 0));
      xhr.onload = async () => {
        let payload: { code?: string; message?: string } | null = null;
        try {
          payload = JSON.parse(xhr.responseText);
        } catch {
          payload = null;
        }
        if (xhr.status === 401 && !retried && !cancelled) {
          const refreshed = await fetch(`${env.apiUrl}/api/v1/auth/refresh`, { method: "POST", credentials: "include" }).then(
            (r) => r.ok,
            () => false,
          );
          if (refreshed) {
            attempt(true).then(resolve, reject);
            return;
          }
          window.dispatchEvent(new CustomEvent("pulse:unauthorized"));
        }
        if (xhr.status >= 200 && xhr.status < 300 && payload) {
          resolve(payload as unknown as T);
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
      xhr.send(buildForm());
    });

  return {
    promise: attempt(false),
    cancel: () => {
      cancelled = true;
      current?.abort();
    },
  };
}
