/**
 * PULSE frontend on Cloudflare Workers (static assets + API proxy).
 *
 * - /api/* runs this Worker first (see run_worker_first in wrangler.jsonc) and is
 *   proxied to the Render API on the same origin.
 * - Everything else is served from ./dist by the assets layer, with SPA fallback to
 *   index.html for client-side routes (/tasks, /import/...). Those requests do not
 *   invoke the Worker, so they do not count against the Workers request quota.
 */
import { proxyToApi } from "./proxy.js";

export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url);
    if (pathname === "/api" || pathname.startsWith("/api/")) {
      return proxyToApi(request, env);
    }
    return env.ASSETS.fetch(request);
  },
};
