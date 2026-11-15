/**
 * Cloudflare Pages Function — same-origin proxy for the PULSE API.
 *
 * Every request to /api/* on the Pages domain is forwarded to the Render backend.
 * Keeping the API on the same origin as the frontend keeps the HttpOnly auth
 * cookies first-party (no third-party-cookie blocking, no CORS).
 *
 * Configure PULSE_API_ORIGIN in Pages → Settings → Variables (defaults below).
 */
const DEFAULT_ORIGIN = "https://pulse-api.onrender.com";

// Hop-by-hop / platform headers that must not be forwarded upstream.
const STRIP_REQUEST_HEADERS = ["host", "cf-connecting-ip", "cf-ipcountry", "cf-ray", "cf-visitor", "x-forwarded-proto"];

export async function onRequest(context) {
  const { request, env } = context;
  const origin = (env.PULSE_API_ORIGIN || DEFAULT_ORIGIN).replace(/\/+$/, "");
  const incoming = new URL(request.url);
  const target = origin + incoming.pathname + incoming.search;

  const headers = new Headers(request.headers);
  for (const h of STRIP_REQUEST_HEADERS) headers.delete(h);
  const clientIp = request.headers.get("cf-connecting-ip");
  if (clientIp) headers.set("x-forwarded-for", clientIp);
  headers.set("x-forwarded-host", incoming.host);

  const hasBody = !["GET", "HEAD"].includes(request.method);
  let upstream;
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers,
      body: hasBody ? request.body : undefined,
      // Required by spec-compliant runtimes for streamed request bodies; ignored by workerd.
      ...(hasBody ? { duplex: "half" } : {}),
      redirect: "manual",
    });
  } catch {
    return new Response(
      JSON.stringify({ code: "UPSTREAM_UNAVAILABLE", message: "Serviço temporariamente indisponível. Tente novamente." }),
      { status: 502, headers: { "content-type": "application/json" } },
    );
  }

  // Pass status, body and all headers (including every Set-Cookie) through unchanged.
  const response = new Response(upstream.body, upstream);
  response.headers.set("cache-control", "no-store");
  return response;
}
