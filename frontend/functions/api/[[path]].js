/**
 * Cloudflare Pages Function (only used if the frontend is deployed as a Pages project).
 * The Workers deployment uses worker/index.js instead; both share worker/proxy.js.
 */
import { proxyToApi } from "../../worker/proxy.js";

export function onRequest(context) {
  return proxyToApi(context.request, context.env);
}
