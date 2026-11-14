import {
  AlertOctagon,
  CalendarClock,
  CheckCircle2,
  Clock,
  Flame,
  Hourglass,
  ShieldCheck,
} from "lucide-react";

import { cn } from "@/shared/lib/cn";

export type DeadlineState =
  | "NORMAL"
  | "ATTENTION"
  | "UPCOMING"
  | "TOMORROW"
  | "TODAY"
  | "OVERDUE"
  | "COMPLETED";

interface DeadlineMeta {
  label: string;
  icon: typeof Clock;
  styleClass: string;
  animationClass?: string;
}

const DEADLINE_META: Record<DeadlineState, DeadlineMeta> = {
  NORMAL: {
    label: "No prazo",
    icon: ShieldCheck,
    styleClass:
      "text-[var(--state-normal-fg)] bg-[var(--state-normal-bg)] border-[var(--state-normal-border)]",
  },
  ATTENTION: {
    label: "Atenção",
    icon: Hourglass,
    styleClass:
      "text-[var(--state-attention-fg)] bg-[var(--state-attention-bg)] border-[var(--state-attention-border)]",
  },
  UPCOMING: {
    label: "Próximo",
    icon: CalendarClock,
    styleClass:
      "text-[var(--state-upcoming-fg)] bg-[var(--state-upcoming-bg)] border-[var(--state-upcoming-border)]",
  },
  TOMORROW: {
    label: "Amanhã",
    icon: Clock,
    styleClass:
      "text-[var(--state-tomorrow-fg)] bg-[var(--state-tomorrow-bg)] border-[var(--state-tomorrow-border)]",
  },
  TODAY: {
    label: "Hoje",
    icon: Flame,
    styleClass:
      "text-[var(--state-today-fg)] bg-[var(--state-today-bg)] border-[var(--state-today-border)]",
    animationClass: "pulse-animate-today",
  },
  OVERDUE: {
    label: "Atrasado",
    icon: AlertOctagon,
    styleClass:
      "text-[var(--state-overdue-fg)] bg-[var(--state-overdue-bg)] border-[var(--state-overdue-border)] font-semibold",
    animationClass: "pulse-animate-overdue",
  },
  COMPLETED: {
    label: "Concluído",
    icon: CheckCircle2,
    styleClass:
      "text-[var(--state-completed-fg)] bg-[var(--state-completed-bg)] border-[var(--state-completed-border)]",
  },
};

export interface DeadlineBadgeProps {
  state: DeadlineState;
  labelOverride?: string;
  className?: string;
}

export function DeadlineBadge({ state, labelOverride, className }: DeadlineBadgeProps) {
  const meta = DEADLINE_META[state];
  const Icon = meta.icon;

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-[var(--radius-full)] border px-2.5 py-1 text-xs font-medium leading-none",
        meta.styleClass,
        meta.animationClass,
        className,
      )}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{labelOverride ?? meta.label}</span>
    </span>
  );
}

