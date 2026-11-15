import { motion } from "motion/react";

import { cn } from "@/shared/lib/cn";

/** 0–4 heuristic used only for visual feedback (the backend enforces the real rules). */
export function passwordStrength(pw: string): number {
  if (!pw) return 0;
  let score = 0;
  if (pw.length >= 8) score++;
  if (pw.length >= 12) score++;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score++;
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) score++;
  return Math.min(4, score);
}

const STRENGTH = [
  { label: "Muito fraca", color: "bg-rose-500" },
  { label: "Fraca", color: "bg-rose-400" },
  { label: "Razoável", color: "bg-amber-400" },
  { label: "Boa", color: "bg-cyan-400" },
  { label: "Forte", color: "bg-emerald-400" },
];

export function PasswordStrengthMeter({ password }: { password: string }) {
  const strength = passwordStrength(password);
  return (
    <div className="mt-2 flex items-center gap-3" aria-live="polite">
      <div className="flex flex-1 gap-1.5" aria-hidden="true">
        {[0, 1, 2, 3].map((i) => (
          <span key={i} className="h-1 flex-1 overflow-hidden rounded-full bg-white/10">
            <motion.span
              className={cn("block h-full rounded-full", STRENGTH[strength].color)}
              initial={false}
              animate={{ width: i < strength ? "100%" : "0%" }}
              transition={{ duration: 0.3 }}
            />
          </span>
        ))}
      </div>
      <span className="w-20 text-right text-[11px] text-slate-400">{password ? STRENGTH[strength].label : ""}</span>
    </div>
  );
}
