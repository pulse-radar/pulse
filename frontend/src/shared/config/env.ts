export const env = {
  // Production default is same-origin ("") — the Cloudflare Worker (frontend/worker) proxies /api/* to the backend, which keeps
  // auth cookies first-party. Local development talks to the API directly.
  apiUrl:
    (import.meta.env.VITE_API_URL as string | undefined) ??
    (import.meta.env.PROD ? "" : "http://localhost:8000"),
} as const;

