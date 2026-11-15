import { useEffect, useRef } from "react";

/**
 * Animated "operational radar" backdrop for the auth screens.
 *
 * A drifting constellation of nodes linked by faint edges, a rotating radar sweep
 * that lights up the nodes it passes over ("nothing slips by"), and expanding pulse
 * rings. Canvas 2D only; honours prefers-reduced-motion (renders one static frame)
 * and pauses while the tab is hidden.
 */

interface Node {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
  glow: number; // 0..1, raised when the sweep passes over the node
}

const ACCENT = { r: 99, g: 102, b: 241 }; // indigo
const CYAN = { r: 34, g: 211, b: 238 };
const SWEEP_PERIOD_MS = 6000;
const PULSE_PERIOD_MS = 2600;
// Slow ambient motion: 30 fps is visually identical and halves the cost of
// re-compositing the blurred glass panels layered on top of the canvas.
const FRAME_INTERVAL_MS = 1000 / 30;

const rgba = (c: { r: number; g: number; b: number }, a: number) => `rgba(${c.r},${c.g},${c.b},${a})`;

export function AuthBackdrop() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let width = 0;
    let height = 0;
    let dpr = 1;
    let nodes: Node[] = [];
    let raf = 0;
    let last = performance.now();
    const start = last;

    const radarCenter = () =>
      // Placed where the form card does not cover it: top-left corner on desktop,
      // top-right corner on small screens.
      width >= 1024
        ? { x: width * 0.07, y: height * 0.15, radius: Math.min(width, height) * 0.34 }
        : { x: width * 0.92, y: height * 0.06, radius: Math.min(width, height) * 0.55 };

    const seed = () => {
      const area = width * height;
      const count = Math.max(28, Math.min(width < 640 ? 42 : 95, Math.round(area / 16000)));
      nodes = Array.from({ length: count }, () => ({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.18,
        vy: (Math.random() - 0.5) * 0.18,
        r: 0.8 + Math.random() * 1.6,
        glow: 0,
      }));
    };

    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      seed();
    };

    const draw = (now: number, dt: number) => {
      ctx.clearRect(0, 0, width, height);
      const { x: cx, y: cy, radius } = radarCenter();
      // rAF timestamps can precede `start` by a frame: never let time (and radii) go negative.
      const elapsed = Math.max(0, now - start);
      const sweepAngle = ((elapsed % SWEEP_PERIOD_MS) / SWEEP_PERIOD_MS) * Math.PI * 2;

      // Radar rings
      ctx.lineWidth = 1;
      for (let i = 1; i <= 4; i++) {
        ctx.beginPath();
        ctx.arc(cx, cy, (radius / 4) * i, 0, Math.PI * 2);
        ctx.strokeStyle = rgba(ACCENT, 0.07 + i * 0.012);
        ctx.stroke();
      }
      ctx.beginPath();
      ctx.moveTo(cx - radius, cy);
      ctx.lineTo(cx + radius, cy);
      ctx.moveTo(cx, cy - radius);
      ctx.lineTo(cx, cy + radius);
      ctx.strokeStyle = rgba(ACCENT, 0.06);
      ctx.stroke();

      // Expanding pulse rings
      if (!reduceMotion) {
        for (let k = 0; k < 2; k++) {
          const p = (((elapsed + k * (PULSE_PERIOD_MS / 2)) % PULSE_PERIOD_MS) / PULSE_PERIOD_MS);
          ctx.beginPath();
          ctx.arc(cx, cy, radius * 0.15 + p * radius * 1.05, 0, Math.PI * 2);
          ctx.strokeStyle = rgba(CYAN, 0.28 * (1 - p));
          ctx.lineWidth = 1.5;
          ctx.stroke();
        }
      }

      // Sweep (conic gradient wedge trailing the leading edge)
      if ("createConicGradient" in ctx) {
        const g = ctx.createConicGradient(sweepAngle - Math.PI / 2.2, cx, cy);
        g.addColorStop(0, rgba(CYAN, 0));
        g.addColorStop(0.7, rgba(CYAN, 0));
        g.addColorStop(0.995, rgba(CYAN, 0.22));
        g.addColorStop(1, rgba(CYAN, 0));
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.arc(cx, cy, radius, 0, Math.PI * 2);
        ctx.fillStyle = g;
        ctx.fill();
      }
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(sweepAngle) * radius, cy + Math.sin(sweepAngle) * radius);
      ctx.strokeStyle = rgba(CYAN, 0.55);
      ctx.lineWidth = 1.25;
      ctx.stroke();

      // Nodes: drift, detection by the sweep, edges
      const maxDist = width < 640 ? 95 : 135;
      for (const n of nodes) {
        if (!reduceMotion) {
          n.x += n.vx * dt * 0.06;
          n.y += n.vy * dt * 0.06;
          if (n.x < -20) n.x = width + 20;
          if (n.x > width + 20) n.x = -20;
          if (n.y < -20) n.y = height + 20;
          if (n.y > height + 20) n.y = -20;
        }
        const dx = n.x - cx;
        const dy = n.y - cy;
        const dist = Math.hypot(dx, dy);
        if (dist < radius) {
          let a = Math.atan2(dy, dx);
          if (a < 0) a += Math.PI * 2;
          const diff = Math.abs(((sweepAngle - a + Math.PI * 3) % (Math.PI * 2)) - Math.PI);
          if (diff > Math.PI - 0.12) n.glow = 1;
        }
        n.glow = Math.max(0, n.glow - dt / 1600);
      }

      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i];
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j];
          const d = Math.hypot(a.x - b.x, a.y - b.y);
          if (d < maxDist) {
            const alpha = (1 - d / maxDist) * 0.16 + Math.max(a.glow, b.glow) * 0.25 * (1 - d / maxDist);
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.strokeStyle = rgba(ACCENT, alpha);
            ctx.lineWidth = 0.8;
            ctx.stroke();
          }
        }
      }

      for (const n of nodes) {
        if (n.glow > 0.02) {
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.r + 6 * n.glow, 0, Math.PI * 2);
          ctx.fillStyle = rgba(CYAN, 0.18 * n.glow);
          ctx.fill();
        }
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r + n.glow, 0, Math.PI * 2);
        ctx.fillStyle = n.glow > 0.02 ? rgba(CYAN, 0.55 + 0.45 * n.glow) : rgba(ACCENT, 0.55);
        ctx.fill();
      }

      // Radar core
      const core = ctx.createRadialGradient(cx, cy, 0, cx, cy, 14);
      core.addColorStop(0, rgba(CYAN, 0.95));
      core.addColorStop(1, rgba(CYAN, 0));
      ctx.beginPath();
      ctx.arc(cx, cy, 14, 0, Math.PI * 2);
      ctx.fillStyle = core;
      ctx.fill();
    };

    const loop = (now: number) => {
      raf = requestAnimationFrame(loop);
      if (now - last < FRAME_INTERVAL_MS) return;
      const dt = Math.min(64, now - last);
      last = now;
      draw(now, dt);
    };

    const onVisibility = () => {
      if (document.hidden) {
        cancelAnimationFrame(raf);
      } else if (!reduceMotion) {
        last = performance.now();
        raf = requestAnimationFrame(loop);
      }
    };

    resize();
    const ro = new ResizeObserver(() => {
      resize();
      if (reduceMotion) draw(performance.now(), 16);
    });
    ro.observe(canvas);
    if (reduceMotion) {
      draw(performance.now(), 16);
    } else {
      raf = requestAnimationFrame(loop);
    }
    document.addEventListener("visibilitychange", onVisibility);

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);

  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 overflow-hidden">
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_20%_30%,rgba(99,102,241,0.18),transparent_55%),radial-gradient(ellipse_at_85%_75%,rgba(34,211,238,0.10),transparent_50%),linear-gradient(180deg,#05070d_0%,#070a14_60%,#05070d_100%)]" />
      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" />
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_40%,rgba(5,7,13,0.75)_100%)]" />
    </div>
  );
}
