import { Building2, Check, ChevronRight, Pencil, Users, X } from "lucide-react";
import { useState } from "react";
import { Link, Navigate } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { ErrorsCard } from "@/features/errors/ErrorsCard";
import { TemplatesManagerCard } from "@/features/projects/TemplatesManager";
import { WeeklyReportCard } from "@/features/reports/WeeklyReportCard";
import { useWhatsAppMe } from "@/features/whatsapp/api";
import { WhatsAppGatewayCard } from "@/features/whatsapp/WhatsAppGatewayCard";
import { WhatsAppGroupsCard } from "@/features/whatsapp/WhatsAppGroupsCard";
import { Button, Card, useToast } from "@/shared/ui";

export const isWorkspaceAdminRole = (role: string | undefined | null) => role === "OWNER" || role === "ADMIN";

/** Workspace administration. Only owners/admins; everyone else is sent to their profile. */
export function SettingsPage() {
  const { organization, updateOrganizationName } = useAuth();
  const { toast } = useToast();
  const whatsapp = useWhatsAppMe();
  const [editingName, setEditingName] = useState(false);
  const [orgName, setOrgName] = useState("");
  const [savingName, setSavingName] = useState(false);

  if (organization && !isWorkspaceAdminRole(organization.role)) {
    return <Navigate to="/profile" replace />;
  }

  const handleSaveOrgName = async (e: React.FormEvent) => {
    e.preventDefault();
    if (orgName.trim().length < 2) return;
    setSavingName(true);
    try {
      await updateOrganizationName(orgName.trim());
      setEditingName(false);
      toast({ type: "success", title: "Nome do espaço de trabalho atualizado" });
    } catch {
      toast({ type: "error", title: "Não foi possível atualizar o nome" });
    } finally {
      setSavingName(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Card elevated>
        <div className="flex items-center justify-between gap-3">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]">
              <Building2 className="h-5 w-5" aria-hidden="true" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">Espaço de trabalho</p>
              {editingName ? (
                <form onSubmit={handleSaveOrgName} className="mt-1 flex items-center gap-2">
                  <input
                    type="text"
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    minLength={2}
                    maxLength={150}
                    autoFocus
                    className="h-8 flex-1 rounded-[var(--radius-sm)] border border-[var(--border-focus)] bg-[var(--bg-surface)] px-2.5 text-sm font-semibold text-[var(--text-primary)] focus:outline-none"
                  />
                  <Button type="submit" size="sm" loading={savingName} aria-label="Salvar nome">
                    <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                  <Button type="button" size="sm" variant="ghost" onClick={() => setEditingName(false)} aria-label="Cancelar">
                    <X className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                </form>
              ) : (
                <h2 className="truncate text-base font-bold">{organization?.name}</h2>
              )}
            </div>
          </div>
          {!editingName && (
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={() => {
                setOrgName(organization?.name ?? "");
                setEditingName(true);
              }}
            >
              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
              Renomear
            </Button>
          )}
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

      <ErrorsCard />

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
