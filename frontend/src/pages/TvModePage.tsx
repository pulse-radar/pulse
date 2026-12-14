import { useQuery } from "@tanstack/react-query";
import { AlarmClock, CalendarClock, Flame, Maximize2, Minimize2, Pause, Play, ShieldAlert, X } from "lucide-react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { PulseMark } from "@/features/auth/PulseLogo";
import { useOrganizationMembers } from "@/features/tasks/api";
import type { OperationalDigest, TaskItem } from "@/features/tasks/types";
import { apiRequest } from "@/shared/lib/api-client";
import { cn } from "@/shared/lib/cn";
import { CountUp, UserAvatar } from "@/shared/ui";

const SCENE_MS = 12_000;
const PER_PAGE_WIDE = 6;
const PER_PAGE_NARROW = 1; // phones / portrait screens: one big card at a time

function useNarrow(): boolean {
  const query = "(max-width: 767px), (orientation: portrait) and (max-width: 1024px)";
  const [narrow, setNarrow] = useState(() => typeof window !== "undefined" && window.matchMedia?.(query).matches);
  useEffect(() => {
    const mq = window.matchMedia?.(query);
    if (!mq) return;
    const on = () => setNarrow(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return Boolean(narrow);
}
const REFRESH_MS = 60_000;

type SceneKey = "overdue" | "today" | "d1" | "d3" | "d5" | "d7";

/** Same horizons as the reminders: tomorrow, up to 3, up to 5 and up to 7 days ahead. */
const HORIZONS: { key: SceneKey; from: number; to: number }[] = [
  { key: "d1", from: 1, to: 1 },
  { key: "d3", from: 2, to: 3 },
  { key: "d5", from: 4, to: 5 },
  { key: "d7", from: 6, to: 7 },
];

const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
const daysAhead = (iso: string, now: Date) => Math.round((startOfDay(new Date(iso)) - startOfDay(now)) / 86_400_000);

const SCENES: Record<SceneKey, { title: string; empty: string; icon: typeof Flame; tone: string; glow: string; bar: string }> = {
  overdue: {
    title: "Atrasadas",
    empty: "Nenhuma tarefa atrasada. 👏",
    icon: Flame,
    tone: "text-rose-300",
    glow: "shadow-[0_0_60px_-12px_rgba(244,63,94,0.55)] border-rose-400/30",
    bar: "bg-rose-400",
  },
  today: {
    title: "Vencem hoje",
    empty: "Nada vence hoje.",
    icon: AlarmClock,
    tone: "text-amber-300",
    glow: "shadow-[0_0_60px_-12px_rgba(251,191,36,0.5)] border-amber-300/30",
    bar: "bg-amber-300",
  },
  d1: {
    title: "Amanhã",
    empty: "Nada vence amanhã.",
    icon: CalendarClock,
    tone: "text-yellow-200",
    glow: "shadow-[0_0_60px_-12px_rgba(253,224,71,0.45)] border-yellow-200/30",
    bar: "bg-yellow-200",
  },
  d3: {
    title: "Em até 3 dias",
    empty: "Nada vence em até 3 dias.",
    icon: CalendarClock,
    tone: "text-cyan-300",
    glow: "shadow-[0_0_60px_-12px_rgba(34,211,238,0.5)] border-cyan-300/30",
    bar: "bg-cyan-300",
  },
  d5: {
    title: "Em até 5 dias",
    empty: "Nada vence em até 5 dias.",
    icon: CalendarClock,
    tone: "text-violet-300",
    glow: "shadow-[0_0_60px_-12px_rgba(167,139,250,0.5)] border-violet-300/30",
    bar: "bg-violet-300",
  },
  d7: {
    title: "Em até 7 dias",
    empty: "Nada vence em até 7 dias.",
    icon: CalendarClock,
    tone: "text-slate-300",
    glow: "shadow-[0_0_60px_-12px_rgba(148,163,184,0.45)] border-slate-300/25",
    bar: "bg-slate-300",
  },
};

const WEEKDAY = new Intl.DateTimeFormat("pt-BR", { weekday: "long", day: "numeric", month: "long" });
const TIME = new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit" });
const SHORT = new Intl.DateTimeFormat("pt-BR", { weekday: "short", day: "2-digit", month: "2-digit" });

/** Card grid that fills the screen for any amount of cards (1 big hero card ... 3x2). */
function gridFor(count: number, narrow = false): string {
  if (narrow) return count <= 1 ? "grid-cols-1 grid-rows-1" : "grid-cols-1 grid-rows-2";
  if (count <= 1) return "grid-cols-1 grid-rows-1 mx-auto w-full max-w-[62vw]";
  if (count === 2) return "grid-cols-2 grid-rows-1";
  if (count === 3) return "grid-cols-3 grid-rows-1";
  if (count === 4) return "grid-cols-2 grid-rows-2";
  return "grid-cols-3 grid-rows-2";
}

const capitalizeFirst = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

function dueLabel(task: TaskItem, scene: SceneKey): string {
  if (!task.due_at) return "Sem prazo";
  const due = new Date(task.due_at);
  if (scene === "overdue") {
    const days = Math.max(1, Math.round((task.overdue_seconds ?? 0) / 86400));
    return task.overdue_seconds && task.overdue_seconds < 86400 ? `Atrasada desde ${TIME.format(due)}` : `${days} dia${days > 1 ? "s" : ""} de atraso`;
  }
  if (scene === "today") return task.due_has_time ? `Até ${TIME.format(due)}` : "Hoje (dia todo)";
  if (scene === "d1") return task.due_has_time ? `Amanhã · ${TIME.format(due)}` : "Amanhã (dia todo)";
  return SHORT.format(due).replace(".", "") + (task.due_has_time ? ` · ${TIME.format(due)}` : "");
}

function useClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);
  return now;
}

/** Keep the screen awake while the TV mode is open (where the browser supports it). */
function useWakeLock() {
  useEffect(() => {
    let lock: { release: () => Promise<void> } | null = null;
    const nav = navigator as Navigator & { wakeLock?: { request: (t: "screen") => Promise<{ release: () => Promise<void> }> } };
    const acquire = () => {
      nav.wakeLock?.request("screen").then((l) => (lock = l)).catch(() => undefined);
    };
    acquire();
    const onVisible = () => document.visibilityState === "visible" && acquire();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      document.removeEventListener("visibilitychange", onVisible);
      void lock?.release().catch(() => undefined);
    };
  }, []);
}

function TaskTile({
  task,
  scene,
  avatar,
  index,
  hero = false,
}: {
  task: TaskItem;
  scene: SceneKey;
  avatar?: string | null;
  index: number;
  hero?: boolean;
}) {
  const meta = SCENES[scene];
  const reduce = false;
  return (
    <motion.article
      initial={reduce ? false : { opacity: 0, y: 28, scale: 0.96 }}
      animate={reduce ? { opacity: 1 } : { opacity: 1, y: [0, -7, 0], scale: 1 }}
      // The exit has its own finite transition: the idle float repeats forever and would
      // otherwise keep exiting cards alive (they piled up and squeezed the new ones).
      exit={
        reduce
          ? { opacity: 0, transition: { duration: 0.2 } }
          : { opacity: 0, y: -20, scale: 0.97, transition: { duration: 0.3, repeat: 0 } }
      }
      transition={{
        opacity: { duration: 0.55, delay: reduce ? 0 : index * 0.08 },
        scale: { duration: 0.55, delay: reduce ? 0 : index * 0.08, ease: [0.22, 1, 0.36, 1] },
        // gentle idle float so the screen never looks frozen
        y: { duration: 5 + (index % 3), delay: index * 0.4, repeat: Infinity, ease: "easeInOut" },
      }}
      className={cn(
        "relative flex min-h-0 flex-col justify-between overflow-hidden rounded-3xl border bg-white/[0.04] backdrop-blur-md",
        hero ? "p-[3.6vh]" : "p-[2.2vh]",
        meta.glow,
      )}
    >
      {!reduce && (
        <motion.span
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 -left-1/3 w-1/3 -skew-x-12 bg-gradient-to-r from-transparent via-white/[0.06] to-transparent"
          animate={{ left: ["-35%", "135%"] }}
          transition={{ duration: 2.4, delay: 1.2 + index * 0.35, repeat: Infinity, repeatDelay: 7, ease: "easeInOut" }}
        />
      )}
      {task.project && (
        <span aria-hidden="true" className="absolute inset-y-0 left-0 w-1.5" style={{ backgroundColor: task.project.color }} />
      )}
      <div className="min-w-0">
        <div className="flex items-center justify-between gap-3">
          <span className={cn("text-[1.6vh] font-semibold uppercase tracking-[0.18em]", meta.tone)}>{dueLabel(task, scene)}</span>
          {(task.priority === "URGENT" || task.priority === "HIGH") && (
            <span className="rounded-full bg-rose-500/20 px-2.5 py-0.5 text-[1.4vh] font-bold uppercase tracking-wider text-rose-200">
              {task.priority === "URGENT" ? "Urgente" : "Alta"}
            </span>
          )}
        </div>
        <h3 className={cn("mt-[1vh] line-clamp-3 font-bold leading-tight text-white", hero ? "text-[5vh]" : "text-[2.9vh]")}>
          {task.title}
        </h3>
        {task.project && (
          <div className={cn("mt-[1.2vh] inline-flex max-w-full items-center gap-2 rounded-xl border border-white/15 bg-white/[0.08] font-semibold text-white", hero ? "px-4 py-2 text-[2.5vh]" : "px-3 py-1.5 text-[1.8vh]")}>
            <span
              aria-hidden="true"
              className="h-[1.1em] w-1.5 shrink-0 rounded-full"
              style={{ backgroundColor: task.project.color, boxShadow: `0 0 14px ${task.project.color}` }}
            />
            <span className="truncate">{task.project.name}</span>
          </div>
        )}
        {task.checklist_total > 0 && (
          <div className="mt-[1.2vh] flex items-center gap-3" aria-label={`Checklist ${task.checklist_completed} de ${task.checklist_total}`}>
            <div className="h-[0.7vh] flex-1 overflow-hidden rounded-full bg-white/10">
              <div
                className="h-full rounded-full bg-gradient-to-r from-indigo-400 to-cyan-300 transition-[width] duration-700"
                style={{ width: `${task.progress_percent ?? 0}%` }}
              />
            </div>
            <span className={cn("font-mono text-slate-300", hero ? "text-[2vh]" : "text-[1.5vh]")}>{task.progress_percent ?? 0}%</span>
          </div>
        )}
      </div>
      <div className="mt-[1.6vh] flex items-center gap-3">
        <UserAvatar name={task.assignee?.full_name ?? "?"} url={avatar} size={hero ? 64 : 40} />
        <span className={cn("truncate font-medium text-slate-200", hero ? "text-[2.8vh]" : "text-[1.9vh]")}>{task.assignee?.full_name ?? "Sem responsável"}</span>
        {task.risk_level === "HIGH" || task.risk_level === "CRITICAL" ? (
          <span className="ml-auto inline-flex items-center gap-1 text-[1.5vh] font-semibold text-amber-200">
            <ShieldAlert className="h-[1.8vh] w-[1.8vh]" aria-hidden="true" />
            Risco {task.risk_score}%
          </span>
        ) : null}
      </div>
    </motion.article>
  );
}

/** Full-screen "office TV / screensaver": today's work, rotating on its own. */
export function TvModePage() {
  const navigate = useNavigate();
  const { organization } = useAuth();
  const now = useClock();
  const reduce = false;
  useWakeLock();

  const digest = useQuery({
    queryKey: ["tv", "digest"],
    queryFn: () => apiRequest<OperationalDigest>("/api/v1/calendar/digest?period=weekly"),
    refetchInterval: REFRESH_MS,
    refetchIntervalInBackground: true,
  });
  const members = useOrganizationMembers();
  const avatars = useMemo(
    () => new Map((members.data ?? []).map((m) => [m.user_id, m.avatar_url])),
    [members.data],
  );

  const buckets = useMemo(() => {
    const d = digest.data;
    const map: Record<SceneKey, TaskItem[]> = { overdue: [], today: [], d1: [], d3: [], d5: [], d7: [] };
    if (!d) return map;
    map.overdue = d.overdue;
    map.today = d.due_today;
    const ref = new Date();
    for (const t of d.upcoming) {
      if (t.status === "DONE" || !t.due_at) continue;
      const ahead = daysAhead(t.due_at, ref);
      const h = HORIZONS.find((x) => ahead >= x.from && ahead <= x.to);
      if (h) map[h.key].push(t);
    }
    return map;
    // the day changes the buckets: recompute when data refreshes (every minute)
  }, [digest.data]);

  const narrow = useNarrow();
  const pages = useMemo(() => {
    const out: { scene: SceneKey; items: TaskItem[]; page: number; pages: number }[] = [];
    if (!digest.data) return out;
    (["overdue", "today", "d1", "d3", "d5", "d7"] as SceneKey[]).forEach((scene) => {
      const items = buckets[scene];
      if (items.length === 0) return; // only windows that have work
      const per = narrow ? PER_PAGE_NARROW : PER_PAGE_WIDE;
      const total = Math.ceil(items.length / per);
      for (let p = 0; p < total; p++) out.push({ scene, items: items.slice(p * per, (p + 1) * per), page: p + 1, pages: total });
    });
    return out;
  }, [buckets, digest.data, narrow]);

  // `cycle` always advances (even with a single page) so each scene replays its entrance.
  const [cycle, setCycle] = useState(0);
  const [paused, setPaused] = useState(false);
  const [fullscreen, setFullscreen] = useState(Boolean(document.fullscreenElement));
  const index = pages.length ? ((cycle % pages.length) + pages.length) % pages.length : 0;
  const current = pages.length ? pages[index] : null;

  const next = useCallback(() => setCycle((c) => c + 1), []);
  const prev = useCallback(() => setCycle((c) => c - 1), []);

  useEffect(() => {
    if (paused) return;
    const id = window.setTimeout(next, SCENE_MS);
    return () => window.clearTimeout(id);
  }, [cycle, paused, next]);

  const exit = useCallback(() => {
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
    navigate("/dashboard");
  }, [navigate]);

  const toggleFullscreen = useCallback(() => {
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
    else void document.documentElement.requestFullscreen?.().catch(() => undefined);
  }, []);

  useEffect(() => {
    const onFs = () => setFullscreen(Boolean(document.fullscreenElement));
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !document.fullscreenElement) exit();
      else if (e.key === "ArrowRight") next();
      else if (e.key === "ArrowLeft") prev();
      else if (e.key === " ") {
        e.preventDefault();
        setPaused((p) => !p);
      } else if (e.key.toLowerCase() === "f") toggleFullscreen();
    };
    document.addEventListener("fullscreenchange", onFs);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("fullscreenchange", onFs);
      window.removeEventListener("keydown", onKey);
    };
  }, [exit, next, prev, toggleFullscreen]);

  const ticker = [...buckets.overdue, ...buckets.today, ...buckets.d1, ...buckets.d3, ...buckets.d5, ...buckets.d7];
  const tickerRepeats = ticker.length > 0 ? Math.max(1, Math.ceil(6 / ticker.length)) : 1;
  const tickerTrack = Array.from({ length: tickerRepeats }, () => ticker).flat();
  // constant reading speed: ~7 characters per second, never faster than 20s per lap
  const tickerSeconds = Math.max(20, Math.round(tickerTrack.reduce((n, t) => n + t.title.length + 24, 0) / 7));
  const meta = current ? SCENES[current.scene] : SCENES.today;
  const SceneIcon = meta.icon;
  const kpis = [
    { label: "Atrasadas", value: buckets.overdue.length, tone: "text-rose-300" },
    { label: "Hoje", value: buckets.today.length, tone: "text-amber-300" },
    { label: "Amanhã", value: buckets.d1.length, tone: "text-yellow-200" },
    { label: "Até 3 dias", value: buckets.d3.length, tone: "text-cyan-300" },
    { label: "Até 5 dias", value: buckets.d5.length, tone: "text-violet-300" },
    { label: "Até 7 dias", value: buckets.d7.length, tone: "text-slate-300" },
  ];

  return (
    <MotionConfig reducedMotion="never">
    <div data-tv-mode="true" className="dark fixed inset-0 z-[60] flex flex-col overflow-hidden bg-[#05060f] text-white" role="region" aria-label="Modo TV">
      {/* Ambient light that drifts slowly (also avoids burn-in on office screens). */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0">
        <motion.div
          className="absolute -left-[10vw] -top-[20vh] h-[70vh] w-[60vw] rounded-full bg-indigo-600/25 blur-[120px]"
          animate={reduce ? undefined : { x: [0, 120, 0], y: [0, 60, 0] }}
          transition={{ duration: 40, repeat: Infinity, ease: "easeInOut" }}
        />
        <motion.div
          className="absolute -bottom-[25vh] right-[-10vw] h-[70vh] w-[55vw] rounded-full bg-cyan-500/20 blur-[120px]"
          animate={reduce ? undefined : { x: [0, -140, 0], y: [0, -50, 0] }}
          transition={{ duration: 46, repeat: Infinity, ease: "easeInOut" }}
        />
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,transparent_0%,rgba(5,6,15,0.65)_80%)]" />
      </div>

      {/* Header */}
      <header className="relative flex items-center justify-between gap-6 px-[3vw] pt-[3vh]">
        <div className="flex min-w-0 items-center gap-4">
          <PulseMark size={52} />
          <div className="min-w-0">
            <p className="truncate text-[2.4vh] font-bold tracking-[0.2em]">PULSE</p>
            <p className="truncate text-[1.7vh] text-slate-400">{organization?.name}</p>
          </div>
          <span className="ml-3 inline-flex items-center gap-2 rounded-full border border-emerald-400/30 bg-emerald-400/10 px-3 py-1 text-[1.5vh] font-semibold text-emerald-200">
            <span className="relative flex h-2.5 w-2.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-70" />
              <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400" />
            </span>
            Ao vivo
          </span>
        </div>
        <div className="text-right">
          <p className="font-mono text-[6.5vh] font-bold leading-none tabular-nums">
            {TIME.format(now)}
            <span className="text-[3.2vh] text-slate-500">:{String(now.getSeconds()).padStart(2, "0")}</span>
          </p>
          <p className="mt-1 text-[1.9vh] text-slate-300">{capitalizeFirst(WEEKDAY.format(now))}</p>
        </div>
      </header>

      {/* KPIs */}
      <section aria-label="Indicadores" className="relative grid grid-cols-3 gap-2 px-[3vw] pt-[3vh] md:grid-cols-6 md:gap-[1.2vw]">
        {kpis.map((k) => (
          <div key={k.label} className="rounded-3xl border border-white/10 bg-white/[0.04] px-[1.6vw] py-[1.8vh] backdrop-blur-md">
            <p className="truncate text-[1.5vh] font-semibold uppercase tracking-[0.14em] text-slate-400">{k.label}</p>
            <CountUp value={k.value} className={cn("mt-1 block font-mono text-[5.4vh] font-bold leading-none tabular-nums", k.tone)} />
          </div>
        ))}
      </section>

      {/* Scene */}
      <main className="relative flex min-h-0 flex-1 flex-col px-[3vw] pt-[3vh]">
        <div className="flex items-center justify-between">
          <AnimatePresence mode="wait">
            <motion.h2
              key={current ? `${current.scene}-${current.page}-${cycle}` : "loading"}
              initial={reduce ? false : { opacity: 0, x: -24 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: 24 }}
              transition={{ duration: 0.4 }}
              className={cn("flex items-center gap-3 text-[3.6vh] font-bold", meta.tone)}
            >
              <SceneIcon className="h-[3.6vh] w-[3.6vh]" aria-hidden="true" />
              {current || digest.isLoading ? meta.title : "Tudo em dia"}
              {current && current.pages > 1 && (
                <span className="text-[2vh] font-medium text-slate-500">
                  {current.page}/{current.pages}
                </span>
              )}
            </motion.h2>
          </AnimatePresence>
          <div className="flex items-center gap-2" aria-hidden="true">
            {pages.map((p, i) => (
              <span
                key={`${p.scene}-${p.page}`}
                className={cn("h-2 rounded-full transition-all duration-500", i === index % Math.max(1, pages.length) ? cn("w-8", SCENES[p.scene].bar) : "w-2 bg-white/20")}
              />
            ))}
          </div>
        </div>

        <div className="mt-[2vh] min-h-0 flex-1">
          {digest.isLoading ? (
            <p className="text-[2.4vh] text-slate-400">Carregando o painel…</p>
          ) : !current ? (
            <motion.p
              key="all-clear"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="flex h-full items-center justify-center text-center text-[4vh] font-semibold text-slate-300"
            >
              Nada atrasado nem vencendo nos próximos 7 dias. ✨
            </motion.p>
          ) : (
            <AnimatePresence mode="wait">
              {current && (
                <motion.div
                  key={`${cycle}-${current.scene}-${current.page}`}
                  exit={{ opacity: 0, transition: { duration: 0.35 } }}
                  className={cn("grid h-full gap-[1.5vw]", narrow && "gap-[2vh]", gridFor(current.items.length, narrow))}
                >
                  {current.items.map((t, i) => (
                    <TaskTile
                      key={t.id}
                      task={t}
                      scene={current.scene}
                      avatar={t.assignee ? avatars.get(t.assignee.id) : null}
                      index={i}
                      hero={current.items.length === 1}
                    />
                  ))}
                </motion.div>
              )}
            </AnimatePresence>
          )}
        </div>

        {/* scene timer */}
        {!paused && pages.length > 0 && (
          <div className="mt-[2vh] h-1 overflow-hidden rounded-full bg-white/10" aria-hidden="true">
            <motion.div
              key={cycle}
              className={cn("h-full", meta.bar)}
              initial={{ width: "0%" }}
              animate={{ width: "100%" }}
              transition={{ duration: SCENE_MS / 1000, ease: "linear" }}
            />
          </div>
        )}
      </main>

      {/* Ticker */}
      <footer className="relative mt-[2vh] overflow-hidden border-t border-white/10 bg-black/30 py-[1.6vh]">
        {ticker.length > 0 ? (
          <div
            className="pulse-tv-marquee flex w-max whitespace-nowrap text-[2vh] text-slate-300"
            style={{
              animation: `pulse-marquee ${tickerSeconds}s linear infinite`,
              animationPlayState: paused ? "paused" : "running",
            }}
          >
            {[0, 1].map((copy) => (
            <div key={copy} aria-hidden={copy === 1} className="flex min-w-[100vw] shrink-0 justify-around gap-12 pr-12">
            {tickerTrack.map((t, idx) => (
              <span key={`${t.id}-${idx}`} className="inline-flex items-center gap-2">
                <span className={t.deadline_state === "OVERDUE" ? "text-rose-300" : buckets.today.includes(t) ? "text-amber-300" : "text-cyan-300"}>●</span>
                {t.due_at ? (
                  <strong className="font-mono">
                    {buckets.overdue.includes(t) || buckets.today.includes(t)
                      ? t.due_has_time
                        ? TIME.format(new Date(t.due_at))
                        : "hoje"
                      : SHORT.format(new Date(t.due_at)).replace(".", "")}
                  </strong>
                ) : null}
                {t.title}
                {t.assignee && <span className="text-slate-500">— {t.assignee.full_name.split(" ")[0]}</span>}
              </span>
            ))}
            </div>
            ))}
          </div>
        ) : (
          <p className="text-center text-[2vh] text-slate-400">Tudo em dia por aqui. Bom trabalho, equipe! ✨</p>
        )}
      </footer>

      {/* Controls (fade in on hover) */}
      <div className="group fixed right-4 top-4 z-10">
        <div className="flex gap-2 opacity-0 transition-opacity duration-300 group-hover:opacity-100 focus-within:opacity-100">
          <button type="button" onClick={() => setPaused((p) => !p)} aria-label={paused ? "Continuar" : "Pausar"} className="rounded-full bg-white/10 p-2.5 text-white backdrop-blur hover:bg-white/20 cursor-pointer">
            {paused ? <Play className="h-5 w-5" /> : <Pause className="h-5 w-5" />}
          </button>
          <button type="button" onClick={toggleFullscreen} aria-label={fullscreen ? "Sair da tela cheia" : "Tela cheia"} className="rounded-full bg-white/10 p-2.5 text-white backdrop-blur hover:bg-white/20 cursor-pointer">
            {fullscreen ? <Minimize2 className="h-5 w-5" /> : <Maximize2 className="h-5 w-5" />}
          </button>
          <button type="button" onClick={exit} aria-label="Sair do Modo TV" className="rounded-full bg-white/10 p-2.5 text-white backdrop-blur hover:bg-white/20 cursor-pointer">
            <X className="h-5 w-5" />
          </button>
        </div>
      </div>
    </div>
    </MotionConfig>
  );
}
