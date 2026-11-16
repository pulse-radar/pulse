import { Moon, Sun } from "lucide-react";

import { cn } from "@/shared/lib/cn";
import { useTheme, type ResolvedTheme } from "@/shared/theme/ThemeProvider";

const OPTIONS: Array<{ value: ResolvedTheme; label: string; icon: typeof Sun }> = [
  { value: "light", label: "Tema claro", icon: Sun },
  { value: "dark", label: "Tema escuro", icon: Moon },
];

export function ThemeToggle() {
  const { resolvedTheme, setPreference } = useTheme();

  return (
    <div
      role="group"
      aria-label="Selecionar tema"
      className="inline-flex items-center gap-1 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-1"
    >
      {OPTIONS.map(({ value, label, icon: Icon }) => {
        const active = resolvedTheme === value;
        return (
          <button
            key={value}
            type="button"
            onClick={() => setPreference(value)}
            aria-label={label}
            title={label}
            aria-pressed={active}
            className={cn(
              "inline-flex h-8 w-8 items-center justify-center rounded-[var(--radius-sm)] transition-all cursor-pointer",
              active
                ? "bg-[var(--bg-surface-elevated)] text-[var(--text-primary)] shadow-[var(--shadow-xs)]"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]",
            )}
          >
            <Icon className="h-4 w-4" aria-hidden="true" />
          </button>
        );
      })}
    </div>
  );
}

