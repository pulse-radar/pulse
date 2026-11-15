import { AlertOctagon, CheckCircle2, Flame, ShieldAlert } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";

import { PulseWordmark } from "./PulseLogo";

// All masculine: they must agree with "Nenhum".
const WORDS = ["prazo", "risco", "lembrete", "compromisso"];

const SIGNALS = [
  {
    icon: AlertOctagon,
    title: "Renovar contrato do fornecedor",
    meta: "Atrasada há 2 dias",
    tone: "text-rose-300 border-rose-400/30 bg-rose-500/10",
    pulse: "bg-rose-400",
    speed: 1.2,
  },
  {
    icon: Flame,
    title: "Enviar relatório trimestral",
    meta: "Vence hoje · 18:00",
    tone: "text-orange-200 border-orange-300/30 bg-orange-400/10",
    pulse: "bg-orange-300",
    speed: 2.4,
  },
  {
    icon: ShieldAlert,
    title: "Lançamento da campanha",
    meta: "Risco 82% · Alto",
    tone: "text-violet-200 border-violet-300/30 bg-violet-400/10",
    pulse: "bg-violet-300",
    speed: 0,
  },
  {
    icon: CheckCircle2,
    title: "Revisar proposta comercial",
    meta: "Concluída antes do prazo",
    tone: "text-emerald-200 border-emerald-300/30 bg-emerald-400/10",
    pulse: "bg-emerald-300",
    speed: 0,
  },
];

function RotatingWord() {
  const [i, setI] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => setI((v) => (v + 1) % WORDS.length), 2400);
    return () => window.clearInterval(id);
  }, []);
  return (
    <span className="relative inline-flex overflow-hidden pb-1 align-bottom">
      <AnimatePresence mode="popLayout" initial={false}>
      <motion.span
        key={WORDS[i]}
        initial={{ y: "100%", opacity: 0 }}
        animate={{ y: "0%", opacity: 1 }}
        exit={{ y: "-100%", opacity: 0 }}
        transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
        className="inline-block bg-[linear-gradient(90deg,#a5b4fc,#22d3ee)] bg-clip-text text-transparent [-webkit-text-fill-color:transparent]"
      >
        {WORDS[i]}
      </motion.span>
      </AnimatePresence>
    </span>
  );
}

/** Desktop-only brand panel showing the product's core idea in motion. */
export function AuthShowcase() {
  return (
    <motion.aside
      initial={{ opacity: 0, x: 24 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1], delay: 0.15 }}
      className="relative hidden min-h-[560px] overflow-hidden rounded-[28px] border border-white/10 bg-[linear-gradient(160deg,rgba(30,27,75,0.75)_0%,rgba(12,18,38,0.85)_55%,rgba(8,47,73,0.55)_100%)] p-10 shadow-[0_40px_120px_-30px_rgba(0,0,0,0.9)] backdrop-blur-md lg:flex lg:flex-col"
    >
      {/* decorative orbit */}
      <div aria-hidden="true" className="pointer-events-none absolute -right-24 -top-24 h-80 w-80 rounded-full border border-white/5" />
      <motion.div
        aria-hidden="true"
        className="pointer-events-none absolute -right-16 -top-16 h-64 w-64 rounded-full border-2 border-dashed border-cyan-300/10"
        animate={{ rotate: 360 }}
        transition={{ duration: 60, repeat: Infinity, ease: "linear" }}
      />
      <div aria-hidden="true" className="pointer-events-none absolute -bottom-32 -left-20 h-72 w-72 rounded-full bg-indigo-500/20 blur-3xl" />

      <PulseWordmark />

      <div className="mt-10 lg:mt-auto lg:pt-10">
        <p className="text-[11px] font-semibold uppercase tracking-[0.32em] text-cyan-300/80">
          Prazos sob controle
        </p>
        <h2 className="mt-4 font-[var(--font-display)] text-[44px] font-extrabold leading-[1.05] tracking-tight text-white xl:text-[52px]">
          Nenhum <RotatingWord />
          <br />
          passa batido.
        </h2>
        <p className="mt-4 max-w-md text-sm leading-relaxed text-slate-300/80">
          Tarefas, prazos e riscos num só lugar — com lembretes que chegam antes da hora e alertas
          que avisam o que precisa de atenção agora.
        </p>

        <ul className="mt-8 space-y-2.5">
          {SIGNALS.map((s, i) => {
            const Icon = s.icon;
            return (
              <motion.li
                key={s.title}
                initial={{ opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.6 + i * 0.12, duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
                className={`flex items-center gap-3 rounded-2xl border px-4 py-3 ${s.tone}`}
              >
                <span className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-white/5">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  {s.speed > 0 && (
                    <motion.span
                      aria-hidden="true"
                      className={`absolute inset-0 rounded-xl ${s.pulse}`}
                      initial={{ opacity: 0.35, scale: 1 }}
                      animate={{ opacity: 0, scale: 1.7 }}
                      transition={{ duration: s.speed, repeat: Infinity, ease: "easeOut" }}
                    />
                  )}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold text-white">{s.title}</span>
                  <span className="block text-xs opacity-90">{s.meta}</span>
                </span>
              </motion.li>
            );
          })}
        </ul>
      </div>

      <div className="mt-8 flex items-center justify-between border-t border-white/10 pt-5 text-[10px] font-semibold uppercase tracking-[0.3em] text-slate-400">
        <span>Tarefas · Prazos · Projetos · Risco</span>
        <span className="relative flex h-2.5 w-2.5">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60 motion-reduce:animate-none" />
          <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400" />
        </span>
      </div>
    </motion.aside>
  );
}
