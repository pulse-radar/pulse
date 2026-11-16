import { useEffect, useState } from "react";
import {
  Bell,
  CalendarDays,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Command,
  Download,
  FileUp,
  FolderKanban,
  LayoutDashboard,
  Gauge,
  LogOut,
  UserRound,
  Menu,
  Plus,
  Settings,
  Users,
  X,
  ScrollText,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { PulseMark } from "@/features/auth/PulseLogo";
import { ErrorBoundary } from "@/features/errors/ErrorBoundary";
import { NotificationBell } from "@/features/notifications/NotificationBell";
import { CreateTaskModal } from "@/features/tasks/CreateTaskModal";
import { cn } from "@/shared/lib/cn";
import { useInstallPrompt } from "@/features/pwa/InstallApp";
import { useOrganizationMembers } from "@/features/tasks/api";
import { Button, ThemeToggle, UserAvatar } from "@/shared/ui";

import { CommandPalette } from "./CommandPalette";

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  badge?: string;
}

const SETTINGS_ITEM: NavItem = { to: "/settings", label: "Configurações", icon: Settings };
const MANAGER_ITEM: NavItem = { to: "/manager", label: "Painel do gestor", icon: Gauge };
const AUDIT_ITEM: NavItem = { to: "/audit", label: "Auditoria", icon: ScrollText };
const PROFILE_ITEM: NavItem = { to: "/profile", label: "Meu perfil", icon: UserRound };

const NAV_ITEMS: NavItem[] = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/tasks", label: "Minhas tarefas", icon: CheckSquare },
  { to: "/import", label: "Importar tarefas", icon: FileUp },
  { to: "/projects", label: "Projetos", icon: FolderKanban },
  { to: "/calendar", label: "Calendário", icon: CalendarDays },
  { to: "/teams", label: "Equipes", icon: Users },
  { to: "/notifications", label: "Notificações", icon: Bell },
];

const MOBILE_TABS: NavItem[] = [
  { to: "/dashboard", label: "Início", icon: LayoutDashboard },
  { to: "/tasks", label: "Tarefas", icon: CheckSquare },
  { to: "/calendar", label: "Agenda", icon: CalendarDays },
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
    title: "Configurações",
    subtitle: "Administração do espaço de trabalho, WhatsApp e grupos",
  },
  "/audit": {
    title: "Auditoria",
    subtitle: "Quem fez o quê e quando no espaço de trabalho",
  },
  "/manager": {
    title: "Painel do gestor",
    subtitle: "Carga de trabalho, atrasos e pontualidade da equipe",
  },
  "/profile": {
    title: "Meu perfil",
    subtitle: "Seus dados, tema, WhatsApp e sessão",
  },
};

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName.toLowerCase();
  return tag === "input" || tag === "textarea" || tag === "select" || target.isContentEditable;
}

export function initials(name: string | undefined | null): string {
  if (!name) return "?";
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const first = parts[0]?.[0] ?? "";
  const last = parts.length > 1 ? parts[parts.length - 1][0] : "";
  return (first + last).toUpperCase() || "?";
}

function Avatar({ name, size = 36 }: { name?: string | null; size?: number }) {
  const { user } = useAuth();
  const members = useOrganizationMembers();
  const url = members.data?.find((m) => m.user_id === user?.id)?.avatar_url ?? user?.avatar_url;
  return <UserAvatar name={name} url={url} size={size} />;
}

/** Sidebar link with an animated "active pill" that slides between items. */
function SideLink({ item, collapsed, layoutGroup }: { item: NavItem; collapsed: boolean; layoutGroup: string }) {
  const { to, label, icon: Icon, badge } = item;
  return (
    <NavLink
      to={to}
      title={collapsed ? label : undefined}
      className={({ isActive }) =>
        cn(
          "group relative flex min-h-10 items-center gap-2.5 rounded-[var(--radius-sm)] px-3 text-sm font-medium transition-colors",
          isActive ? "text-[var(--text-primary)]" : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]",
          collapsed && "justify-center px-0",
        )
      }
    >
      {({ isActive }) => (
        <>
          {isActive && (
            <motion.span
              layoutId={layoutGroup}
              transition={{ type: "spring", stiffness: 420, damping: 34 }}
              className="absolute inset-0 rounded-[var(--radius-sm)] border border-[var(--card-border-glow)] bg-[var(--accent-primary-subtle)]"
            >
              <span className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-[image:var(--accent-gradient)]" />
            </motion.span>
          )}
          {!isActive && (
            <span className="absolute inset-0 rounded-[var(--radius-sm)] bg-[var(--bg-surface-hover)] opacity-0 transition-opacity group-hover:opacity-100" />
          )}
          <Icon
            className={cn(
              "relative h-[18px] w-[18px] shrink-0 transition-transform group-hover:scale-110",
              isActive && "text-[var(--accent-primary)]",
            )}
            aria-hidden="true"
          />
          {!collapsed && <span className="relative truncate">{label}</span>}
          {!collapsed && badge && (
            <span className="relative ml-auto rounded-[var(--radius-full)] bg-[var(--bg-surface-muted)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--text-muted)]">
              {badge}
            </span>
          )}
        </>
      )}
    </NavLink>
  );
}

export function AppShell() {
  const { user, organization, logout } = useAuth();
  const isAdmin = organization?.role === "OWNER" || organization?.role === "ADMIN";
  const installPrompt = useInstallPrompt();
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

  // Section key for page transitions (job ids under /import/ share the same page).
  const pageKey = location.pathname.startsWith("/import") ? "/import" : location.pathname;

  return (
    <div className="flex min-h-dvh text-[var(--text-primary)]">
      {/* Desktop & Tablet Sidebar */}
      <aside
        className={cn(
          "pulse-glass hidden shrink-0 border-r border-[var(--border-subtle)] transition-[width] duration-200 md:sticky md:top-0 md:flex md:h-dvh md:flex-col",
          sidebarCollapsed ? "md:w-[76px]" : "md:w-64",
        )}
      >
        <div className={cn("flex h-16 items-center gap-2 px-4", sidebarCollapsed ? "justify-center" : "justify-between")}>
          <div className="flex min-w-0 items-center gap-2.5">
            <PulseMark size={34} ring={false} />
            {!sidebarCollapsed && (
              <div className="min-w-0 leading-tight">
                <span className="block font-[var(--font-display)] text-[15px] font-extrabold tracking-[0.14em]">PULSE</span>
                <span className="block truncate text-[11px] text-[var(--text-muted)]">
                  {organization?.name ?? "Workspace"}
                </span>
              </div>
            )}
          </div>
          {!sidebarCollapsed && (
            <button
              type="button"
              onClick={() => setSidebarCollapsed(true)}
              aria-label="Recolher barra lateral"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--radius-xs)] text-[var(--text-muted)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
        </div>

        {sidebarCollapsed && (
          <button
            type="button"
            onClick={() => setSidebarCollapsed(false)}
            aria-label="Expandir barra lateral"
            className="mx-auto mb-1 flex h-8 w-8 items-center justify-center rounded-[var(--radius-xs)] text-[var(--text-muted)] hover:bg-[var(--bg-surface-hover)] hover:text-[var(--text-primary)] cursor-pointer"
          >
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          </button>
        )}

        <div className="px-3 pt-2">
          <button
            type="button"
            onClick={() => setCreateTaskOpen(true)}
            title={sidebarCollapsed ? "Nova tarefa (N)" : undefined}
            className={cn(
              "group flex min-h-10 w-full items-center gap-2 rounded-[var(--radius-sm)] bg-[image:var(--accent-gradient)] px-3 text-sm font-semibold text-white shadow-[var(--accent-glow)] transition-[filter,transform] hover:brightness-110 active:scale-[0.98] cursor-pointer",
              sidebarCollapsed && "justify-center px-0",
            )}
          >
            <Plus className="h-4 w-4 transition-transform group-hover:rotate-90" aria-hidden="true" />
            {!sidebarCollapsed && (
              <>
                <span>Nova tarefa</span>
                <kbd className="ml-auto rounded bg-white/20 px-1.5 py-0.5 font-mono text-[10px]">N</kbd>
              </>
            )}
          </button>
        </div>

        <nav aria-label="Navegação principal" className="flex-1 space-y-1 overflow-y-auto p-3">
          {!sidebarCollapsed && (
            <p className="px-3 pb-1.5 pt-2 text-[10px] font-semibold uppercase tracking-[0.2em] text-[var(--text-muted)]">
              Navegação
            </p>
          )}
          {NAV_ITEMS.map((item) => (
            <SideLink key={item.to} item={item} collapsed={sidebarCollapsed} layoutGroup="sidebar-active" />
          ))}
          {isAdmin && (
            <>
              {!sidebarCollapsed && (
                <p className="px-3 pb-1.5 pt-4 text-[10px] font-semibold uppercase tracking-[0.2em] text-[var(--text-muted)]">
                  Administração
                </p>
              )}
              <SideLink item={MANAGER_ITEM} collapsed={sidebarCollapsed} layoutGroup="sidebar-active" />
              <SideLink item={AUDIT_ITEM} collapsed={sidebarCollapsed} layoutGroup="sidebar-active" />
              <SideLink item={SETTINGS_ITEM} collapsed={sidebarCollapsed} layoutGroup="sidebar-active" />
            </>
          )}
        </nav>

        <div className="border-t border-[var(--border-subtle)] p-3">
          <div className={cn("flex items-center gap-2.5 rounded-[var(--radius-md)] p-2", !sidebarCollapsed && "bg-[var(--bg-surface-muted)]/60")}>
            <NavLink to="/profile" title="Meu perfil" className="shrink-0 rounded-full">
              <Avatar name={user?.full_name} size={34} />
            </NavLink>
            {!sidebarCollapsed && (
              <>
                <NavLink to="/profile" className="min-w-0 flex-1">
                  <span className="block truncate text-xs font-semibold text-[var(--text-primary)]">{user?.full_name}</span>
                  <span className="block truncate text-[11px] text-[var(--text-muted)]">Meu perfil</span>
                </NavLink>
                <button
                  type="button"
                  onClick={handleLogout}
                  aria-label="Sair"
                  title="Sair"
                  className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--radius-xs)] text-[var(--text-muted)] transition-colors hover:bg-[var(--state-today-bg)] hover:text-[var(--state-today-fg)] cursor-pointer"
                >
                  <LogOut className="h-4 w-4" aria-hidden="true" />
                </button>
              </>
            )}
          </div>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="pulse-glass sticky top-0 z-[var(--z-sticky)] flex h-16 items-center justify-between gap-3 border-b border-[var(--border-subtle)] px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <PulseMark size={32} ring={false} className="md:hidden" />
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={pageKey}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.2 }}
                className="min-w-0"
              >
                <h1 className="truncate text-base font-bold text-[var(--text-primary)] sm:text-lg">{pageMeta.title}</h1>
                <p className="hidden truncate text-xs text-[var(--text-secondary)] sm:block">{pageMeta.subtitle}</p>
              </motion.div>
            </AnimatePresence>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              aria-label="Abrir Command Palette"
              className="hidden min-h-10 items-center gap-2 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)]/70 px-3 text-xs text-[var(--text-secondary)] transition-colors hover:border-[var(--card-border-glow)] hover:text-[var(--text-primary)] sm:inline-flex cursor-pointer"
            >
              <Command className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden lg:inline">Buscar ou executar…</span>
              <kbd className="hidden lg:inline rounded-[var(--radius-xs)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10px]">
                Ctrl K
              </kbd>
            </button>

            <NotificationBell />
            <div className="hidden sm:block">
              <ThemeToggle />
            </div>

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

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-5 pb-28 sm:px-6 sm:py-6 md:pb-10">
          <motion.div
            key={pageKey}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.32, ease: [0.22, 1, 0.36, 1] }}
          >
            <ErrorBoundary key={location.pathname}>
              <Outlet context={{ openCreateTask: () => setCreateTaskOpen(true) }} />
            </ErrorBoundary>
          </motion.div>
        </main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav
        aria-label="Navegação mobile"
        className="pulse-glass fixed inset-x-3 bottom-3 z-[var(--z-sticky)] flex items-center justify-around rounded-[22px] border border-[var(--border-subtle)] px-2 py-1.5 shadow-[var(--shadow-lg)] md:hidden"
      >
        {MOBILE_TABS.slice(0, 2).map(({ to, label, icon: Icon }) => (
          <MobileTab key={to} to={to} label={label} icon={Icon} />
        ))}
        <button
          type="button"
          onClick={() => setCreateTaskOpen(true)}
          aria-label="Criar nova tarefa"
          className="-mt-7 flex h-14 w-14 items-center justify-center rounded-full bg-[image:var(--accent-gradient)] text-white shadow-[var(--accent-glow)] ring-4 ring-[var(--bg-canvas)] transition-transform active:scale-95 cursor-pointer"
        >
          <Plus className="h-6 w-6" aria-hidden="true" />
        </button>
        <MobileTab to={MOBILE_TABS[2].to} label={MOBILE_TABS[2].label} icon={MOBILE_TABS[2].icon} />
        <button
          type="button"
          onClick={() => setMobileMenuOpen(true)}
          className="flex min-h-12 min-w-14 flex-col items-center justify-center gap-0.5 rounded-[var(--radius-sm)] px-2 text-[11px] font-medium text-[var(--text-secondary)] cursor-pointer"
        >
          <Menu className="h-5 w-5" aria-hidden="true" />
          <span>Menu</span>
        </button>
      </nav>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileMenuOpen && (
          <div className="fixed inset-0 z-[var(--z-drawer)] flex justify-end md:hidden" role="dialog" aria-modal="true" aria-label="Menu">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileMenuOpen(false)}
              className="fixed inset-0 bg-black/55 backdrop-blur-sm"
            />
            <motion.div
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ type: "spring", stiffness: 380, damping: 38 }}
              className="relative z-10 flex h-full w-[min(20rem,86vw)] flex-col border-l border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 shadow-[var(--shadow-lg)]"
            >
              <div className="flex items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
                <div className="flex min-w-0 items-center gap-3">
                  <Avatar name={user?.full_name} size={40} />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-bold">{user?.full_name}</p>
                    <p className="truncate text-xs text-[var(--text-muted)]">{organization?.name}</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileMenuOpen(false)}
                  aria-label="Fechar menu"
                  className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[var(--radius-sm)] text-[var(--text-secondary)] cursor-pointer"
                >
                  <X className="h-5 w-5" aria-hidden="true" />
                </button>
              </div>

              <div className="mt-4 flex-1 space-y-1 overflow-y-auto">
                {NAV_ITEMS.map((item, i) => (
                  <motion.div
                    key={item.to}
                    initial={{ opacity: 0, x: 16 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: 0.04 * i + 0.05 }}
                  >
                    <SideLink item={item} collapsed={false} layoutGroup="drawer-active" />
                  </motion.div>
                ))}
                <SideLink item={PROFILE_ITEM} collapsed={false} layoutGroup="drawer-active" />
                {isAdmin && <SideLink item={MANAGER_ITEM} collapsed={false} layoutGroup="drawer-active" />}
                {isAdmin && <SideLink item={AUDIT_ITEM} collapsed={false} layoutGroup="drawer-active" />}
                {isAdmin && <SideLink item={SETTINGS_ITEM} collapsed={false} layoutGroup="drawer-active" />}
              </div>

              <div className="space-y-3 border-t border-[var(--border-subtle)] pt-4">
                {installPrompt.canPrompt && !installPrompt.installed && (
                  <Button type="button" variant="secondary" className="w-full justify-start" onClick={() => void installPrompt.install()}>
                    <Download className="h-4 w-4" aria-hidden="true" />
                    <span>Instalar o app PULSE</span>
                  </Button>
                )}
                <ThemeToggle />
                <Button type="button" variant="secondary" className="w-full justify-start text-[var(--state-today-fg)]" onClick={handleLogout}>
                  <LogOut className="h-4 w-4" aria-hidden="true" />
                  <span>Sair da conta</span>
                </Button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} onOpenCreateTask={() => setCreateTaskOpen(true)} />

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

function MobileTab({ to, label, icon: Icon }: { to: string; label: string; icon: typeof LayoutDashboard }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        cn(
          "relative flex min-h-12 min-w-14 flex-col items-center justify-center gap-0.5 rounded-[var(--radius-sm)] px-2 text-[11px] font-medium transition-colors",
          isActive ? "text-[var(--accent-primary)]" : "text-[var(--text-secondary)]",
        )
      }
    >
      {({ isActive }) => (
        <>
          {isActive && (
            <motion.span
              layoutId="mobile-tab-active"
              className="absolute -top-1.5 h-1 w-6 rounded-full bg-[image:var(--accent-gradient)]"
              transition={{ type: "spring", stiffness: 500, damping: 36 }}
            />
          )}
          <Icon className="h-5 w-5" aria-hidden="true" />
          <span>{label}</span>
        </>
      )}
    </NavLink>
  );
}
