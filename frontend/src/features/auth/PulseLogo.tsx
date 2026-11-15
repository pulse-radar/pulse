import { motion } from "motion/react";

import { cn } from "@/shared/lib/cn";

/** PULSE mark: a heartbeat (ECG) line drawn inside a glowing badge. */
export function PulseMark({
  size = 40,
  animated = true,
  ring = true,
  className,
}: {
  size?: number;
  animated?: boolean;
  /** Repeating pulse ring around the badge (off inside dense UI like the sidebar). */
  ring?: boolean;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "relative flex shrink-0 items-center justify-center rounded-[28%] bg-[linear-gradient(135deg,#6366f1_0%,#8b5cf6_55%,#22d3ee_120%)] shadow-[0_0_0_1px_rgba(255,255,255,0.08),0_10px_30px_-8px_rgba(99,102,241,0.8)]",
        className,
      )}
      style={{ width: size, height: size }}
    >
      <svg viewBox="0 0 40 24" className="w-[70%]" fill="none" aria-hidden="true">
        <motion.path
          d="M1 13 H11 L14 6 L18 20 L22 3 L26 16 L28 13 H39"
          stroke="white"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
          initial={animated ? { pathLength: 0, opacity: 0.4 } : false}
          animate={{ pathLength: 1, opacity: 1 }}
          transition={{ duration: 1.4, ease: "easeInOut", delay: 0.2 }}
        />
      </svg>
      {animated && ring && (
        <motion.span
          className="absolute inset-0 rounded-[28%] ring-2 ring-cyan-300/60"
          initial={{ opacity: 0.7, scale: 1 }}
          animate={{ opacity: 0, scale: 1.45 }}
          transition={{ duration: 2.2, repeat: Infinity, ease: "easeOut", delay: 1.4 }}
        />
      )}
    </div>
  );
}

export function PulseWordmark({ subtitle = true }: { subtitle?: boolean }) {
  return (
    <div className="flex items-center gap-3">
      <PulseMark size={40} />
      <div className="leading-none">
        <span className="block font-[var(--font-display)] text-xl font-extrabold tracking-[0.18em] text-white">
          PULSE
        </span>
        {subtitle && (
          <span className="mt-1 block text-[9px] font-semibold uppercase tracking-[0.32em] text-cyan-200/70">
            Radar operacional
          </span>
        )}
      </div>
    </div>
  );
}
