import { BellRing, ChevronRight, LogOut, Mail, Pencil, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { MfaCard } from "@/features/auth/MfaCard";
import { WhatsAppChannel } from "@/features/whatsapp/WhatsAppChannel";
import { useNotificationPreferences } from "@/features/notifications/api";
import { useOrganizationMembers } from "@/features/tasks/api";
import { InstallAppCard } from "@/features/pwa/InstallApp";
import { PushCard } from "@/features/push/PushCard";
import { CalendarSyncCard } from "@/features/calendar/CalendarSyncCard";
import { AutoCaptureCard } from "@/features/capture/AutoCaptureCard";
import { MemberEditModal } from "@/features/teams/MemberEditModal";
import { Button, Card, ThemeToggle, UserAvatar } from "@/shared/ui";

const ROLE_LABEL: Record<string, string> = {
  OWNER: "Dono",
  ADMIN: "Administrador",
  MEMBER: "Membro",
  VIEWER: "Leitor",
};

/** Personal area: who I am, my theme, my WhatsApp, sign out. Open to every user. */
export function ProfilePage() {
  const { user, organization, logout } = useAuth();
  const prefs = useNotificationPreferences();
  const members = useOrganizationMembers();
  const me = members.data?.find((m) => m.user_id === user?.id);
  const [editing, setEditing] = useState(false);
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <Card elevated>
        <div className="flex items-center gap-4">
          <UserAvatar name={me?.full_name ?? user?.full_name} url={me?.avatar_url ?? user?.avatar_url} size={56} />
          <div className="min-w-0">
            <h2 className="truncate text-lg font-bold">{me?.full_name ?? user?.full_name}</h2>
            <p className="flex items-center gap-1.5 truncate text-sm text-[var(--text-secondary)]">
              <Mail className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {user?.email}
            </p>
            {me?.department && <p className="text-xs text-[var(--text-secondary)]">{me.department}</p>}
            {organization && (
              <p className="mt-1 flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                {ROLE_LABEL[organization.role] ?? organization.role} em <strong className="font-semibold">{organization.name}</strong>
              </p>
            )}
          </div>
          {me && (
            <Button type="button" size="sm" variant="secondary" className="ml-auto shrink-0" onClick={() => setEditing(true)}>
              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
              Editar
            </Button>
          )}
        </div>
      </Card>
      {editing && me && <MemberEditModal member={me} isSelf isAdmin={false} onClose={() => setEditing(false)} />}

      <Card>
        <h2 className="text-base font-bold">Aparência</h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">Escolha entre o tema claro ou escuro.</p>
        <div className="mt-4">
          <ThemeToggle />
        </div>
      </Card>

      <InstallAppCard />

      <PushCard />

      <CalendarSyncCard />

      {organization?.role !== "VIEWER" && <AutoCaptureCard />}

      <MfaCard recommended={organization?.role === "OWNER" || organization?.role === "ADMIN"} />

      <Card>
        <h2 className="text-base font-bold">Meu WhatsApp</h2>
        <div className="mt-3 text-sm">
          <WhatsAppChannel enabled={prefs.data?.whatsapp_enabled ?? false} />
        </div>
        <Link
          to="/notifications/preferences"
          className="mt-3 flex items-center justify-between rounded-[var(--radius-sm)] px-1 py-2 text-sm text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)]"
        >
          <span className="flex items-center gap-2">
            <BellRing className="h-4 w-4" aria-hidden="true" />
            Horários e antecedência dos lembretes
          </span>
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      </Card>

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold">Sessão</h2>
            <p className="text-sm text-[var(--text-secondary)]">Encerre sua sessão com segurança neste dispositivo.</p>
          </div>
          <Button type="button" variant="danger" onClick={handleLogout}>
            <LogOut className="h-4 w-4" aria-hidden="true" />
            <span>Sair da conta</span>
          </Button>
        </div>
      </Card>
    </div>
  );
}
