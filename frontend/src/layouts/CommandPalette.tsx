import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  Bell,
  CalendarDays,
  CheckSquare,
  FileUp,
  FolderKanban,
  Gauge,
  LayoutDashboard,
  LogOut,
  MonitorPlay,
  Plus,
  Search,
  Settings,
  SunMoon,
  UserRound,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { apiRequest } from "@/shared/lib/api-client";
import { cn } from "@/shared/lib/cn";
import { useTheme } from "@/shared/theme/ThemeProvider";

export interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  onOpenCreateTask: () => void;
}

interface SearchHit {
  id: string;
  title: string;
  subtitle: string | null;
  status: string | null;
  color: string | null;
}

interface SearchResponse {
  tasks: SearchHit[];
  projects: SearchHit[];
  people: SearchHit[];
}

interface CommandItem {
  id: string;
  label: string;
  hint?: string | null;
  group: string;
  shortcut?: string;
  icon: typeof LayoutDashboard;
  action: () => void;
}

/** Lowercase without accents ("Reunião" matches "reuniao"). */
const fold = (text: string) => text.toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "");

export function CommandPalette({ open, onClose, onOpenCreateTask }: CommandPaletteProps) {
  const navigate = useNavigate();
  const { logout, organization } = useAuth();
  const isAdmin = organization?.role === "OWNER" || organization?.role === "ADMIN";
  const { resolvedTheme, setPreference } = useTheme();
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const id = window.setTimeout(() => setDebounced(query.trim()), 200);
    return () => window.clearTimeout(id);
  }, [query]);
  const search = useQuery({
    queryKey: ["search", debounced],
    queryFn: () => apiRequest<SearchResponse>(`/api/v1/search?q=${encodeURIComponent(debounced)}`),
    enabled: open && debounced.length >= 2,
    staleTime: 15_000,
  });

  const commands: CommandItem[] = useMemo(
    () => [
      {
        id: "create-task",
        label: "Criar nova tarefa",
        group: "Ações rápidas",
        shortcut: "N",
        icon: Plus,
        action: () => {
          onClose();
          onOpenCreateTask();
        },
      },
      {
        id: "import-tasks",
        label: "Importar tarefas (planilha, PDF ou texto)",
        group: "Ações rápidas",
        icon: FileUp,
        action: () => {
          onClose();
          navigate("/import");
        },
      },
      {
        id: "go-dashboard",
        label: "Ir para Dashboard",
        group: "Navegação",
        icon: LayoutDashboard,
        action: () => {
          navigate("/dashboard");
          onClose();
        },
      },
      {
        id: "go-tasks",
        label: "Abrir Minhas tarefas",
        group: "Navegação",
        icon: CheckSquare,
        action: () => {
          navigate("/tasks");
          onClose();
        },
      },
      {
        id: "go-projects",
        label: "Abrir Projetos",
        group: "Navegação",
        icon: FolderKanban,
        action: () => {
          navigate("/projects");
          onClose();
        },
      },
      {
        id: "go-calendar",
        label: "Abrir Calendário",
        group: "Navegação",
        icon: CalendarDays,
        action: () => {
          navigate("/calendar");
          onClose();
        },
      },
      {
        id: "go-notifications",
        label: "Abrir Notificações",
        group: "Navegação",
        icon: Bell,
        action: () => {
          navigate("/notifications");
          onClose();
        },
      },
      {
        id: "go-tv",
        label: "Abrir Modo TV (tela cheia)",
        group: "Navegação",
        icon: MonitorPlay,
        action: () => {
          navigate("/tv");
          onClose();
        },
      },
      {
        id: "go-profile",
        label: "Abrir Meu perfil",
        group: "Conta",
        icon: UserRound,
        action: () => {
          navigate("/profile");
          onClose();
        },
      },
      ...(isAdmin
        ? [
            {
              id: "go-manager",
              label: "Abrir Painel do gestor",
              group: "Navegação",
              icon: Gauge,
              action: () => {
                navigate("/manager");
                onClose();
              },
            },
            {
              id: "go-settings",
              label: "Abrir Configurações (administração)",
              group: "Navegação",
              icon: Settings,
              action: () => {
                navigate("/settings");
                onClose();
              },
            },
          ]
        : []),
      {
        id: "toggle-theme",
        label: `Alternar tema (atual: ${resolvedTheme === "dark" ? "Escuro" : "Claro"})`,
        group: "Preferências",
        icon: SunMoon,
        action: () => {
          setPreference(resolvedTheme === "dark" ? "light" : "dark");
          onClose();
        },
      },
      {
        id: "logout",
        label: "Sair da conta",
        group: "Conta",
        icon: LogOut,
        action: () => {
          onClose();
          void logout().then(() => navigate("/login"));
        },
      },
    ],
    [navigate, onClose, onOpenCreateTask, resolvedTheme, setPreference, logout, isAdmin],
  );

  const filtered = useMemo(() => {
    const q = fold(query.trim());
    if (!q) return commands;
    const hits: CommandItem[] = [];
    const data = debounced.length >= 2 ? search.data : undefined;
    for (const t of data?.tasks ?? [])
      hits.push({
        id: `task-${t.id}`,
        label: t.title,
        hint: t.subtitle,
        group: t.status === "DONE" ? "Tarefa concluída" : "Tarefa",
        icon: CheckSquare,
        action: () => {
          navigate(`/tasks?task=${t.id}`);
          onClose();
        },
      });
    for (const p of data?.projects ?? [])
      hits.push({
        id: `project-${p.id}`,
        label: p.title,
        hint: p.subtitle,
        group: "Projeto",
        icon: FolderKanban,
        action: () => {
          navigate(`/projects/${p.id}`);
          onClose();
        },
      });
    for (const person of data?.people ?? [])
      hits.push({
        id: `person-${person.id}`,
        label: person.title,
        hint: person.subtitle,
        group: "Pessoa",
        icon: UserRound,
        action: () => {
          navigate(`/teams?member=${person.id}`);
          onClose();
        },
      });
    const actions = commands.filter((c) => fold(c.label).includes(q) || fold(c.group).includes(q));
    return [...hits, ...actions];
  }, [commands, query, debounced, search.data, navigate, onClose]);

  useEffect(() => {
    if (open) {
      setQuery("");
      setSelectedIndex(0);
      window.setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [open]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((prev) => (filtered.length ? (prev + 1) % filtered.length : 0));
      return;
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((prev) =>
        filtered.length ? (prev - 1 + filtered.length) % filtered.length : 0,
      );
      return;
    }
    if (e.key === "Enter" && filtered[selectedIndex]) {
      e.preventDefault();
      filtered[selectedIndex].action();
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <div
          className="fixed inset-0 z-[var(--z-palette)] flex items-start justify-center px-4 pt-[12vh]"
          role="dialog"
          aria-modal="true"
          aria-label="Command Palette"
        >
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/55 backdrop-blur-xs"
          />

          <motion.div
            initial={{ opacity: 0, y: -12, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8, scale: 0.98 }}
            transition={{ duration: 0.16 }}
            onKeyDown={handleKeyDown}
            className="relative z-10 w-full max-w-lg overflow-hidden rounded-[var(--radius-xl)] border border-[var(--border-default)] bg-[var(--bg-surface)] shadow-[var(--shadow-lg)]"
          >
            <div className="flex items-center gap-2.5 border-b border-[var(--border-subtle)] px-4 py-3">
              <Search className="h-4 w-4 text-[var(--text-muted)]" aria-hidden="true" />
              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Busque tarefas, projetos, pessoas ou ações…"
                aria-label="Buscar"
                className="w-full bg-transparent text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
              />
              <kbd className="rounded-[var(--radius-xs)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                ESC
              </kbd>
            </div>

            <div className="max-h-80 overflow-y-auto p-2" role="listbox">
              {filtered.length === 0 ? (
                <p className="px-3 py-6 text-center text-sm text-[var(--text-muted)]">
                  {search.isFetching ? "Buscando…" : `Nada encontrado para "${query}".`}
                </p>
              ) : (
                filtered.map((item, idx) => {
                  const Icon = item.icon;
                  const active = idx === selectedIndex;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      role="option"
                      aria-selected={active}
                      onMouseEnter={() => setSelectedIndex(idx)}
                      onClick={item.action}
                      className={cn(
                        "flex w-full items-center justify-between gap-3 rounded-[var(--radius-sm)] px-3 py-2.5 text-left text-sm transition-colors cursor-pointer",
                        active
                          ? "bg-[var(--accent-primary-subtle)] text-[var(--text-primary)]"
                          : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)]",
                      )}
                    >
                      <span className="flex min-w-0 items-center gap-2.5">
                        <Icon className="h-4 w-4 shrink-0 text-[var(--accent-primary)]" aria-hidden="true" />
                        <span className="min-w-0">
                          <span className="block truncate font-medium">{item.label}</span>
                          {item.hint && <span className="block truncate text-xs text-[var(--text-muted)]">{item.hint}</span>}
                        </span>
                      </span>
                      <span className="flex items-center gap-2">
                        <span className="text-[11px] text-[var(--text-muted)]">{item.group}</span>
                        {item.shortcut && (
                          <kbd className="rounded-[var(--radius-xs)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                            {item.shortcut}
                          </kbd>
                        )}
                      </span>
                    </button>
                  );
                })
              )}
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

