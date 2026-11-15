import { useEffect, useState } from "react";
import {
  Activity,
  Bell,
  CalendarDays,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Command,
  FileUp,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Menu,
  Plus,
  Settings,
  Users,
  X,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { NotificationBell } from "@/features/notifications/NotificationBell";
import { CreateTaskModal } from "@/features/tasks/CreateTaskModal";
import { cn } from "@/shared/lib/cn";
import { Button, ThemeToggle } from "@/shared/ui";

import { CommandPalette } from "./CommandPalette";

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  badge?: string;
}

const NAV_ITEMS: NavItem[] = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/tasks", label: "Minhas tarefas", icon: CheckSquare },
  { to: "/import", label: "Importar tarefas", icon: FileUp },
  { to: "/projects", label: "Projetos", icon: FolderKanban },
  { to: "/calendar", label: "Calendário", icon: CalendarDays },
  { to: "/teams", label: "Equipes", icon: Users },
  { to: "/notifications", label: "Notificações", icon: Bell },
];

const PAGE_TITLES: Record<string, { title: string; subtitle: string }> = {
  "/dashboard": {
    title: "Dashboard Operacional",
    subtitle: "O que precisa de atenção agora no seu espaço de trabalho",
  },
  "/tasks": {
    title: "Minhas Tarefas",
    subtitle: "Acompanhe prazos, prioridades e risco operacional",
  },
  "/import": {
    title: "Importar tarefas",
    subtitle: "Planilhas, CSV, PDF ou texto — você revisa antes de criar",
  },
  "/projects": {
    title: "Projetos",
    subtitle: "Organize iniciativas e acompanhe entregas",
  },
  "/calendar": {
    title: "Calendário",
    subtitle: "Visão temporal de prazos e entregas",
  },
  "/teams": {
    title: "Equipes",
    subtitle: "Colaboradores e responsabilidades",
  },
  "/notifications": {
    title: "Notificações",
    subtitle: "Central de lembretes e alertas",
  },
  "/notifications/preferences": {
    title: "Preferências de Notificações",
    subtitle: "Timezone, horários de envio e antecedências de lembretes",
  },
  "/settings": {
    title: "Perfil e Configurações",
    subtitle: "Preferências da conta, tema e espaço de trabalho",
  },
};

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName.toLowerCase();
  return (
    tag === "input" ||
    tag === "textarea" ||
    tag === "select" ||
    target.isContentEditable
  );
}

export function AppShell() {
  const { user, organization, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [createTaskOpen, setCreateTaskOpen] = useState(false);

  const pageMeta = PAGE_TITLES[location.pathname] ??
    (location.pathname.startsWith("/import/") ? PAGE_TITLES["/import"] : undefined) ?? {
    title: "PULSE",
    subtitle: "Radar operacional",
  };

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
        return;
      }

      if (
        !e.ctrlKey &&
        !e.metaKey &&
        !e.altKey &&
        e.key.toLowerCase() === "n" &&
        !paletteOpen &&
        !createTaskOpen &&
        !isTypingTarget(e.target)
      ) {
        e.preventDefault();
        setCreateTaskOpen(true);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [paletteOpen, createTaskOpen]);

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="flex min-h-dvh bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Desktop & Tablet Sidebar */}
      <aside
        className={cn(
          "hidden md:flex md:flex-col md:sticky md:top-0 md:h-dvh shrink-0 border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] transition-all duration-200",
          sidebarCollapsed ? "md:w-[74px]" : "md:w-64",
        )}
      >
        <div className="flex h-16 items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-4">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[var(--radius-sm)] bg-[var(--accent-primary)] text-white shadow-[var(--shadow-xs)]">
              <Activity className="h-5 w-5" aria-hidden="true" />
            </div>
            {!sidebarCollapsed && (
              <div className="min-w-0">
                <span className="block font-[var(--font-display)] text-sm font-extrabold tracking-tight">
                  PULSE
                </span>
                <span className="block truncate text-[11px] text-[var(--text-muted)]">
                  {organization?.name ?? "Workspace"}
                </span>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={() => setSidebarCollapsed((c) => !c)}
            aria-label={sidebarCollapsed ? "Expandir barra lateral" : "Recolher barra lateral"}
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--radius-xs)] text-[var(--text-muted)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)] cursor-pointer"
          >
            {sidebarCollapsed ? (
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            ) : (
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        </div>

        <nav aria-label="Navegação principal" className="flex-1 space-y-1 overflow-y-auto p-3">
          {NAV_ITEMS.map(({ to, label, icon: Icon, badge }) => (
            <NavLink
              key={to}
              to={to}
              title={sidebarCollapsed ? label : undefined}
              className={({ isActive }) =>
                cn(
                  "flex min-h-10 items-center justify-between gap-2.5 rounded-[var(--radius-sm)] px-3 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]",
                  sidebarCollapsed && "justify-center px-0",
                )
              }
            >
              <span className="flex items-center gap-2.5 truncate">
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                {!sidebarCollapsed && <span className="truncate">{label}</span>}
              </span>
              {!sidebarCollapsed && badge && (
                <span className="rounded-[var(--radius-full)] bg-[var(--bg-surface-muted)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--text-muted)]">
                  {badge}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-[var(--border-subtle)] p-3 space-y-1">
          <NavLink
            to="/settings"
            title={sidebarCollapsed ? "Perfil e Configurações" : undefined}
            className={({ isActive }) =>
              cn(
                "flex min-h-10 items-center gap-2.5 rounded-[var(--radius-sm)] px-3 text-sm font-medium transition-colors",
                isActive
                  ? "bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]"
                  : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)]",
                sidebarCollapsed && "justify-center px-0",
              )
            }
          >
            <Settings className="h-4 w-4 shrink-0" aria-hidden="true" />
            {!sidebarCollapsed && (
              <div className="min-w-0 flex-1">
                <span className="block truncate text-xs font-semibold text-[var(--text-primary)]">
                  {user?.full_name}
                </span>
                <span className="block truncate text-[11px] text-[var(--text-muted)]">
                  Configurações
                </span>
              </div>
            )}
          </NavLink>

          <button
            type="button"
            onClick={handleLogout}
            title={sidebarCollapsed ? "Sair" : undefined}
            className={cn(
              "flex min-h-10 w-full items-center gap-2.5 rounded-[var(--radius-sm)] px-3 text-sm font-medium text-[var(--text-secondary)] hover:bg-[var(--state-today-bg)] hover:text-[var(--state-today-fg)] transition-colors cursor-pointer",
              sidebarCollapsed && "justify-center px-0",
            )}
          >
            <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
            {!sidebarCollapsed && <span>Sair</span>}
          </button>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Header */}
        <header className="sticky top-0 z-[var(--z-sticky)] flex h-16 items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/85 px-4 backdrop-blur-md sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--radius-sm)] bg-[var(--accent-primary)] text-white md:hidden">
              <Activity className="h-4 w-4" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <h1 className="truncate text-base font-bold text-[var(--text-primary)] sm:text-lg">
                {pageMeta.title}
              </h1>
              <p className="hidden truncate text-xs text-[var(--text-secondary)] sm:block">
                {pageMeta.subtitle}
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              aria-label="Abrir Command Palette"
              className="hidden sm:inline-flex min-h-10 items-center gap-2 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface-muted)] px-3 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <Command className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Comandos</span>
              <kbd className="rounded-[var(--radius-xs)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10px]">
                Ctrl K
              </kbd>
            </button>

            <NotificationBell />

            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={() => setCreateTaskOpen(true)}
              className="min-h-10"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">Nova tarefa</span>
              <span className="sm:hidden">Nova</span>
            </Button>

            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Abrir menu"
              className="flex h-10 w-10 items-center justify-center rounded-[var(--radius-sm)] border border-[var(--border-subtle)] text-[var(--text-secondary)] md:hidden cursor-pointer"
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </button>
          </div>
        </header>

        {/* Page Content */}
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-5 pb-24 sm:px-6 sm:py-6 md:pb-8">
          <Outlet context={{ openCreateTask: () => setCreateTaskOpen(true) }} />
        </main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav
        aria-label="Navegação mobile"
        className="fixed right-0 bottom-0 left-0 z-[var(--z-sticky)] flex items-center justify-around border-t border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 px-2 py-1.5 backdrop-blur-md md:hidden"
      >
        <NavLink
          to="/dashboard"
          className={({ isActive }) =>
            cn(
              "flex min-h-11 min-w-14 flex-col items-center justify-center gap-0.5 rounded-[var(--radius-sm)] px-2 text-[11px] font-medium",
              isActive ? "text-[var(--accent-primary)]" : "text-[var(--text-secondary)]",
            )
          }
        >
          <LayoutDashboard className="h-5 w-5" aria-hidden="true" />
          <span>Dashboard</span>
        </NavLink>

        <NavLink
          to="/tasks"
          className={({ isActive }) =>
            cn(
              "flex min-h-11 min-w-14 flex-col items-center justify-center gap-0.5 rounded-[var(--radius-sm)] px-2 text-[11px] font-medium",
              isActive ? "text-[var(--accent-primary)]" : "text-[var(--text-secondary)]",
            )
          }
        >
          <CheckSquare className="h-5 w-5" aria-hidden="true" />
          <span>Tarefas</span>
        </NavLink>

        <button
          type="button"
          onClick={() => setCreateTaskOpen(true)}
          aria-label="Criar nova tarefa"
          className="flex h-11 w-11 items-center justify-center rounded-full bg-[var(--accent-primary)] text-white shadow-[var(--shadow-sm)] cursor-pointer"
        >
          <Plus className="h-5 w-5" aria-hidden="true" />
        </button>

        <NavLink
          to="/projects"
          className={({ isActive }) =>
            cn(
              "flex min-h-11 min-w-14 flex-col items-center justify-center gap-0.5 rounded-[var(--radius-sm)] px-2 text-[11px] font-medium",
              isActive ? "text-[var(--accent-primary)]" : "text-[var(--text-secondary)]",
            )
          }
        >
          <FolderKanban className="h-5 w-5" aria-hidden="true" />
          <span>Projetos</span>
        </NavLink>

        <button
          type="button"
          onClick={() => setMobileMenuOpen(true)}
          className="flex min-h-11 min-w-14 flex-col items-center justify-center gap-0.5 rounded-[var(--radius-sm)] px-2 text-[11px] font-medium text-[var(--text-secondary)] cursor-pointer"
        >
          <Menu className="h-5 w-5" aria-hidden="true" />
          <span>Menu</span>
        </button>
      </nav>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileMenuOpen && (
          <div className="fixed inset-0 z-[var(--z-drawer)] flex justify-end md:hidden" role="dialog" aria-modal="true">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileMenuOpen(false)}
              className="fixed inset-0 bg-black/50"
            />
            <motion.div
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ duration: 0.2 }}
              className="relative z-10 flex h-full w-72 flex-col bg-[var(--bg-surface)] p-4 shadow-[var(--shadow-lg)]"
            >
              <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-bold">{user?.full_name}</p>
                  <p className="truncate text-xs text-[var(--text-muted)]">{organization?.name}</p>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileMenuOpen(false)}
                  aria-label="Fechar menu"
                  className="flex h-10 w-10 items-center justify-center rounded-[var(--radius-sm)] text-[var(--text-secondary)]"
                >
                  <X className="h-5 w-5" aria-hidden="true" />
                </button>
              </div>

              <div className="mt-4 flex-1 space-y-1">
                {NAV_ITEMS.map(({ to, label, icon: Icon, badge }) => (
                  <NavLink
                    key={to}
                    to={to}
                    className={({ isActive }) =>
                      cn(
                        "flex min-h-11 items-center justify-between rounded-[var(--radius-sm)] px-3 text-sm font-medium",
                        isActive
                          ? "bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]"
                          : "text-[var(--text-secondary)]",
                      )
                    }
                  >
                    <span className="flex items-center gap-2.5">
                      <Icon className="h-4 w-4" aria-hidden="true" />
                      <span>{label}</span>
                    </span>
                    {badge && (
                      <span className="rounded-[var(--radius-full)] bg-[var(--bg-surface-muted)] px-2 py-0.5 text-[10px] text-[var(--text-muted)]">
                        {badge}
                      </span>
                    )}
                  </NavLink>
                ))}
                <NavLink
                  to="/settings"
                  className="flex min-h-11 items-center gap-2.5 rounded-[var(--radius-sm)] px-3 text-sm font-medium text-[var(--text-secondary)]"
                >
                  <Settings className="h-4 w-4" aria-hidden="true" />
                  <span>Configurações</span>
                </NavLink>
              </div>

              <div className="space-y-3 border-t border-[var(--border-subtle)] pt-4">
                <ThemeToggle />
                <Button
                  type="button"
                  variant="secondary"
                  className="w-full justify-start text-[var(--state-today-fg)]"
                  onClick={handleLogout}
                >
                  <LogOut className="h-4 w-4" aria-hidden="true" />
                  <span>Sair da conta</span>
                </Button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onOpenCreateTask={() => setCreateTaskOpen(true)}
      />

      <CreateTaskModal
        onImport={() => {
          setCreateTaskOpen(false);
          navigate("/import");
        }}
        open={createTaskOpen}
        onClose={() => setCreateTaskOpen(false)}
      />
    </div>
  );
}

