import { motion } from "motion/react";
import { useId } from "react";

import { cn } from "@/shared/lib/cn";

/** Official PULSE mark from pulse-brand: radar arc, ECG wave and cyan terminal node. */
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
  const gradId = useId();

  return (
    <div
      className={cn(
        "relative flex shrink-0 items-center justify-center rounded-[28%] bg-[#080E14] shadow-[0_0_0_1px_rgba(39,52,68,0.9),0_0_24px_rgba(37,99,235,0.28)]",
        className,
      )}
      style={{ width: size, height: size }}
    >
      <svg viewBox="0 0 160 112" className="w-[80%]" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#2563EB" />
            <stop offset="55%" stopColor="#8B5CF6" />
            <stop offset="100%" stopColor="#06B6D4" />
          </linearGradient>
        </defs>
        <path
          d="M18 56 A54 54 0 0 1 124 32"
          stroke={`url(#${gradId})`}
          strokeWidth="8"
          strokeLinecap="round"
          opacity="0.9"
        />
        <motion.path
          d="M18 56 H45 L62 56 L78 30 L96 82 L116 56 H144"
          stroke={`url(#${gradId})`}
          strokeWidth="9"
          strokeLinecap="round"
          strokeLinejoin="round"
          initial={animated ? { pathLength: 0, opacity: 0.45 } : false}
          animate={{ pathLength: 1, opacity: 1 }}
          transition={{ duration: 1.2, ease: "easeInOut", delay: 0.15 }}
        />
        <circle cx="144" cy="56" r="8" fill="#E2E8F0" stroke="#06B6D4" strokeWidth="4" />
      </svg>
      {animated && ring && (
        <motion.span
          className="pointer-events-none absolute inset-0 rounded-[28%] ring-2 ring-[#06B6D4]/55"
          initial={{ opacity: 0.7, scale: 1 }}
          animate={{ opacity: 0, scale: 1.4 }}
          transition={{ duration: 2.2, repeat: Infinity, ease: "easeOut", delay: 1.2 }}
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
        <span className="block font-[var(--font-display)] text-xl font-extrabold tracking-[0.22em] text-white">
          PULSE
        </span>
        {subtitle && (
          <span className="mt-1 block text-[9px] font-semibold uppercase tracking-[0.22em] text-[#94A3B8]">
            Produtividade que antecipa
          </span>
        )}
      </div>
    </div>
  );
}
