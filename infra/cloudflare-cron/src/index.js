/**
 * PULSE scheduler — Cloudflare Workers Cron Trigger (free plan).
 *
 * Every minute it calls POST {PULSE_TICK_URL} with the shared secret. The PULSE API
 * then processes due reminders, pending imports and the retention policy
 * (backend/app/workers/tick.py). The worker holds no business logic and no data.
 */
export default {
  async scheduled(_controller, env, ctx) {
    ctx.waitUntil(tick(env));
  },

  // No public surface: the worker is only meant to run on its schedule.
  async fetch() {
    return new Response("Not found", { status: 404 });
  },
};

async function tick(env) {
  if (!env.PULSE_TICK_URL || !env.CRON_SECRET) {
    console.error("PULSE_TICK_URL and CRON_SECRET must be configured");
    return;
  }
  try {
    const res = await fetch(env.PULSE_TICK_URL, {
      method: "POST",
      headers: { "X-Cron-Secret": env.CRON_SECRET },
      signal: AbortSignal.timeout(55_000),
    });
    console.log(`tick -> ${res.status}`);
  } catch (err) {
    // A cold start or transient error is fine: the next minute retries.
    console.error(`tick failed: ${err}`);
  }
}
