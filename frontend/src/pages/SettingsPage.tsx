import { Building2, ChevronRight, Users } from "lucide-react";
import { Link, Navigate } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { TemplatesManagerCard } from "@/features/projects/TemplatesManager";
import { WeeklyReportCard } from "@/features/reports/WeeklyReportCard";
import { useWhatsAppMe } from "@/features/whatsapp/api";
import { WhatsAppGatewayCard } from "@/features/whatsapp/WhatsAppGatewayCard";
import { WhatsAppGroupsCard } from "@/features/whatsapp/WhatsAppGroupsCard";
import { Card } from "@/shared/ui";

export const isWorkspaceAdminRole = (role: string | undefined | null) => role === "OWNER" || role === "ADMIN";

/** Workspace administration. Only owners/admins; everyone else is sent to their profile. */
export function SettingsPage() {
  const { organization } = useAuth();
  const whatsapp = useWhatsAppMe();

  if (organization && !isWorkspaceAdminRole(organization.role)) {
    return <Navigate to="/profile" replace />;
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Card elevated>
        <div className="flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]">
            <Building2 className="h-5 w-5" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">Espaço de trabalho</p>
            <h2 className="truncate text-base font-bold">{organization?.name}</h2>
          </div>
        </div>
        <Link
          to="/teams"
          className="mt-4 flex items-center justify-between rounded-[var(--radius-sm)] border border-[var(--border-subtle)] px-3 py-2.5 text-sm transition-colors hover:bg-[var(--bg-surface-hover)]"
        >
          <span className="flex items-center gap-2">
            <Users className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
            Membros, convites e times
          </span>
          <ChevronRight className="h-4 w-4 text-[var(--text-muted)]" aria-hidden="true" />
        </Link>
      </Card>

      <WeeklyReportCard />

      <TemplatesManagerCard />

      {whatsapp.data?.is_platform_admin && whatsapp.data.enabled && <WhatsAppGatewayCard />}

      {whatsapp.data?.enabled ? (
        <WhatsAppGroupsCard available={whatsapp.data.available} />
      ) : (
        whatsapp.data && (
          <Card>
            <h2 className="text-base font-bold">WhatsApp</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">O envio por WhatsApp ainda não foi ativado neste servidor.</p>
          </Card>
        )
      )}
    </div>
  );
}
