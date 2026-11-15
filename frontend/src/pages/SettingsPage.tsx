import { Building2, LogOut, User } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { useWhatsAppMe } from "@/features/whatsapp/api";
import { WhatsAppGatewayCard } from "@/features/whatsapp/WhatsAppGatewayCard";
import { WhatsAppGroupsCard } from "@/features/whatsapp/WhatsAppGroupsCard";
import { Button, Card, ThemeToggle } from "@/shared/ui";

export function SettingsPage() {
  const { user, organization, logout } = useAuth();
  const whatsapp = useWhatsAppMe();
  const isWorkspaceAdmin = organization?.role === "OWNER" || organization?.role === "ADMIN";
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <Card elevated>
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]">
            <User className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-base font-bold">{user?.full_name}</h2>
            <p className="text-sm text-[var(--text-secondary)]">{user?.email}</p>
          </div>
        </div>
      </Card>

      <Card>
        <div className="flex items-center gap-2 text-sm font-bold">
          <Building2 className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
          <span>Espaço de trabalho atual</span>
        </div>
        <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
          <div className="rounded-[var(--radius-sm)] bg-[var(--bg-surface-muted)] p-3">
            <span className="text-xs text-[var(--text-muted)]">Organização</span>
            <p className="mt-0.5 font-semibold">{organization?.name}</p>
          </div>
          <div className="rounded-[var(--radius-sm)] bg-[var(--bg-surface-muted)] p-3">
            <span className="text-xs text-[var(--text-muted)]">Seu papel</span>
            <p className="mt-0.5 font-mono font-semibold">{organization?.role}</p>
          </div>
        </div>
      </Card>

      {whatsapp.data?.is_platform_admin && whatsapp.data.enabled && <WhatsAppGatewayCard />}

      {isWorkspaceAdmin && whatsapp.data?.enabled && <WhatsAppGroupsCard available={whatsapp.data.available} />}

      <Card>
        <h2 className="text-base font-bold">Aparência</h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Escolha entre tema claro, escuro ou automático conforme o sistema.
        </p>
        <div className="mt-4">
          <ThemeToggle />
        </div>
      </Card>

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold">Sessão</h2>
            <p className="text-sm text-[var(--text-secondary)]">
              Encerre sua sessão com segurança neste dispositivo.
            </p>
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

