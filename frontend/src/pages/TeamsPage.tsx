import {
  Check,
  Copy,
  Mail,
  MessageCircle,
  Pencil,
  Phone,
  Plus,
  Shield,
  Trash2,
  UserMinus,
  UserPlus,
  Users,
} from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { useOrganizationMembers } from "@/features/tasks/api";
import {
  useAddTeamMember,
  useCreateInvitation,
  useCreateTeam,
  useDeleteTeam,
  useInvitations,
  useRemoveTeamMember,
  useRevokeInvitation,
  useTeams,
  useUpdateMemberRole,
} from "@/features/teams/api";
import { MemberEditModal, WhatsAppStatusBadge } from "@/features/teams/MemberEditModal";
import type { OrganizationMember } from "@/features/tasks/types";
import { ApiError } from "@/shared/lib/api-client";
import { Button, Card, EmptyState, Input, Skeleton, UserAvatar, useToast } from "@/shared/ui";

const ROLE_LABEL: Record<string, string> = { OWNER: "Dono", ADMIN: "Administrador", MEMBER: "Membro", VIEWER: "Leitor" };

function formatPhoneDisplay(digits: string) {
  if (digits.includes("•")) return digits;
  const d = digits.startsWith("55") && digits.length >= 12 ? digits.slice(2) : digits;
  if (d.length === 11) return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
  if (d.length === 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
  return `+${digits}`;
}

export function TeamsPage() {
  const { user, organization } = useAuth();
  const { toast } = useToast();
  const role = organization?.role ?? "MEMBER";
  const isAdmin = role === "OWNER" || role === "ADMIN";
  const isOwner = role === "OWNER";

  const teamsQuery = useTeams();
  const membersQuery = useOrganizationMembers();
  const invitationsQuery = useInvitations(isAdmin);

  const createTeam = useCreateTeam();
  const deleteTeam = useDeleteTeam();
  const addTeamMember = useAddTeamMember();
  const removeTeamMember = useRemoveTeamMember();
  const updateMemberRole = useUpdateMemberRole();
  const createInvitation = useCreateInvitation();
  const revokeInvitation = useRevokeInvitation();

  const [editing, setEditing] = useState<OrganizationMember | null>(null);
  const [searchParams] = useSearchParams();
  const highlightId = searchParams.get("member");
  const [highlight, setHighlight] = useState<string | null>(null);
  useEffect(() => {
    if (!highlightId || !membersQuery.data) return;
    setHighlight(highlightId);
    window.setTimeout(() => document.getElementById(`member-${highlightId}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 50);
    const id = window.setTimeout(() => setHighlight(null), 3500);
    return () => window.clearTimeout(id);
  }, [highlightId, membersQuery.data]);
  const [teamName, setTeamName] = useState("");
  const [teamDesc, setTeamDesc] = useState("");
  const [showTeamForm, setShowTeamForm] = useState(false);

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("MEMBER");
  const [lastInviteLink, setLastInviteLink] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const handleCreateTeam = (e: React.FormEvent) => {
    e.preventDefault();
    if (teamName.trim().length < 2) return;
    createTeam.mutate(
      { name: teamName.trim(), description: teamDesc.trim() || undefined },
      {
        onSuccess: (created) => {
          toast({ type: "success", title: "Equipe criada", description: created.name });
          setTeamName("");
          setTeamDesc("");
          setShowTeamForm(false);
        },
        onError: (err) => {
          toast({
            type: "error",
            title: "Erro ao criar equipe",
            description: err instanceof ApiError ? err.message : "Tente novamente.",
          });
        },
      },
    );
  };

  const handleInvite = (e: React.FormEvent) => {
    e.preventDefault();
    if (!inviteEmail.trim()) return;
    createInvitation.mutate(
      { email: inviteEmail.trim(), role: inviteRole },
      {
        onSuccess: (inv) => {
          setInviteEmail("");
          if (inv.invite_token) {
            const url = `${window.location.origin}/invite?token=${encodeURIComponent(inv.invite_token)}`;
            setLastInviteLink(url);
          }
          toast({ type: "success", title: "Convite criado", description: inv.email });
        },
        onError: (err) => {
          toast({
            type: "error",
            title: "Erro ao enviar convite",
            description: err instanceof ApiError ? err.message : "Verifique o e-mail.",
          });
        },
      },
    );
  };

  const copyLink = async () => {
    if (!lastInviteLink) return;
    try {
      await navigator.clipboard.writeText(lastInviteLink);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast({ type: "info", title: "Copie manualmente o link exibido." });
    }
  };

  return (
    <div className="space-y-6">
      {/* Teams */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-[var(--text-primary)]">
              Equipes
            </h2>
            <p className="text-sm text-[var(--text-secondary)]">
              Agrupe membros por área ou iniciativa para organizar projetos e tarefas.
            </p>
          </div>
          {isAdmin && (
            <Button size="sm" onClick={() => setShowTeamForm((v) => !v)}>
              <Plus className="h-4 w-4" />
              {showTeamForm ? "Fechar" : "Nova equipe"}
            </Button>
          )}
        </div>

        {showTeamForm && isAdmin && (
          <Card className="p-4">
            <form onSubmit={handleCreateTeam} className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <Input
                label="Nome da equipe"
                value={teamName}
                onChange={(e) => setTeamName(e.target.value)}
                placeholder="Ex: Produto & Design"
                required
              />
              <Input
                label="Descrição (opcional)"
                value={teamDesc}
                onChange={(e) => setTeamDesc(e.target.value)}
                placeholder="Responsabilidades da equipe"
              />
              <div className="flex items-end justify-end gap-2">
                <Button type="button" variant="ghost" size="sm" onClick={() => setShowTeamForm(false)}>
                  Cancelar
                </Button>
                <Button type="submit" size="sm" loading={createTeam.isPending}>
                  Criar equipe
                </Button>
              </div>
            </form>
          </Card>
        )}

        {teamsQuery.isLoading ? (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Skeleton className="h-40" />
            <Skeleton className="h-40" />
          </div>
        ) : !teamsQuery.data?.length ? (
          <Card className="p-6">
            <EmptyState
              icon={<Users className="h-5 w-5" />}
              title="Nenhuma equipe criada"
              description="Crie equipes para vincular a projetos e filtrar demandas."
            />
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {teamsQuery.data.map((team) => {
              const memberIds = new Set(team.members.map((m) => m.user_id));
              const availableToAdd = (membersQuery.data ?? []).filter(
                (m) => !memberIds.has(m.user_id),
              );
              return (
                <Card key={team.id} className="p-5 space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                        {team.name}
                      </h3>
                      <p className="text-xs text-[var(--text-secondary)]">
                        {team.description || "Sem descrição"}
                      </p>
                    </div>
                    {isAdmin && (
                      <button
                        type="button"
                        onClick={() => deleteTeam.mutate(team.id)}
                        aria-label={`Excluir equipe ${team.name}`}
                        className="rounded p-1 text-[var(--text-muted)] hover:bg-[var(--state-overdue-bg)] hover:text-[var(--state-overdue-fg)] cursor-pointer"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>

                  <div className="space-y-1.5">
                    <p className="text-xs font-medium text-[var(--text-muted)]">
                      Membros ({team.members.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {team.members.map((tm) => (
                        <span
                          key={tm.user_id}
                          className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] py-0.5 pl-0.5 pr-2.5 text-xs text-[var(--text-primary)]"
                        >
                          <UserAvatar name={tm.full_name} url={tm.avatar_url} size={22} />
                          {tm.full_name}
                          {isAdmin && (
                            <button
                              type="button"
                              onClick={() =>
                                removeTeamMember.mutate({ teamId: team.id, userId: tm.user_id })
                              }
                              aria-label={`Remover ${tm.full_name}`}
                              className="text-[var(--text-muted)] hover:text-[var(--state-overdue-fg)] cursor-pointer"
                            >
                              <UserMinus className="h-3 w-3" />
                            </button>
                          )}
                        </span>
                      ))}
                      {team.members.length === 0 && (
                        <span className="text-xs text-[var(--text-muted)]">Nenhum membro ainda.</span>
                      )}
                    </div>
                  </div>

                  {isAdmin && availableToAdd.length > 0 && (
                    <div className="pt-1">
                      <select
                        value=""
                        onChange={(e) => {
                          if (e.target.value) {
                            addTeamMember.mutate({ teamId: team.id, userId: e.target.value });
                          }
                        }}
                        aria-label={`Adicionar membro em ${team.name}`}
                        className="h-8 w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2.5 text-xs text-[var(--text-secondary)]"
                      >
                        <option value="">+ Adicionar membro à equipe...</option>
                        {availableToAdd.map((m) => (
                          <option key={m.user_id} value={m.user_id}>
                            {m.full_name} ({m.email})
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                </Card>
              );
            })}
          </div>
        )}
      </section>

      {/* Members */}
      <section className="space-y-3">
        <h2 className="text-base font-semibold text-[var(--text-primary)]">
          Membros da organização
        </h2>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {membersQuery.data?.map((m) => {
            const isMe = m.user_id === user?.id;
            const canEdit = isAdmin || isMe;
            return (
              <Card
                key={m.user_id}
                id={`member-${m.user_id}`}
                className={`flex flex-col gap-3 p-4 transition-shadow duration-500 ${highlight === m.user_id ? "ring-2 ring-[var(--accent-primary)] shadow-[var(--accent-glow)]" : ""}`}
              >
                <div className="flex items-start gap-3">
                  <UserAvatar name={m.full_name} url={m.avatar_url} size={48} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-[var(--text-primary)]">
                      {m.full_name} {isMe && <span className="text-xs font-normal text-[var(--text-muted)]">(você)</span>}
                    </p>
                    <p className="truncate text-xs text-[var(--text-secondary)]">{m.department || "Sem setor"}</p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                      {isOwner && !isMe ? (
                        <select
                          value={m.role}
                          aria-label={`Papel de ${m.full_name}`}
                          onChange={(e) =>
                            updateMemberRole.mutate(
                              { userId: m.user_id, role: e.target.value },
                              {
                                onSuccess: () => toast({ type: "success", title: "Papel atualizado" }),
                                onError: (err) =>
                                  toast({
                                    type: "error",
                                    title: "Erro ao atualizar papel",
                                    description: err instanceof ApiError ? err.message : "Erro.",
                                  }),
                              },
                            )
                          }
                          className="h-7 rounded-[var(--radius-xs)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-1.5 text-[11px] font-medium text-[var(--text-primary)]"
                        >
                          <option value="ADMIN">Administrador</option>
                          <option value="MEMBER">Membro</option>
                          <option value="VIEWER">Leitor</option>
                        </select>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[var(--bg-surface-muted)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
                          <Shield className="h-3 w-3" aria-hidden="true" />
                          {ROLE_LABEL[m.role] ?? m.role}
                        </span>
                      )}
                      <WhatsAppStatusBadge status={m.whatsapp_status} />
                    </div>
                  </div>
                </div>
                <dl className="space-y-1 text-xs text-[var(--text-secondary)]">
                  <div className="flex items-center gap-2">
                    <Mail className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" aria-hidden="true" />
                    <dt className="sr-only">E-mail</dt>
                    <dd className="truncate">{m.email}</dd>
                  </div>
                  {m.phone && (
                    <div className="flex items-center gap-2">
                      <Phone className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" aria-hidden="true" />
                      <dt className="sr-only">Telefone</dt>
                      <dd className="truncate">{formatPhoneDisplay(m.phone)}</dd>
                    </div>
                  )}
                  {m.whatsapp && (
                    <div className="flex items-center gap-2">
                      <MessageCircle className="h-3.5 w-3.5 shrink-0 text-emerald-500" aria-hidden="true" />
                      <dt className="sr-only">WhatsApp</dt>
                      <dd className="truncate">{formatPhoneDisplay(m.whatsapp)}</dd>
                    </div>
                  )}
                </dl>
                {canEdit && (
                  <Button type="button" size="sm" variant="secondary" className="mt-auto" onClick={() => setEditing(m)}>
                    <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                    Editar
                  </Button>
                )}
              </Card>
            );
          })}
        </div>
      </section>

      {/* Invitations */}
      {isAdmin && (
        <section className="space-y-4">
          <div>
            <h2 className="text-base font-semibold text-[var(--text-primary)]">
              Convites
            </h2>
            <p className="text-sm text-[var(--text-secondary)]">
              Convide novos participantes com token seguro e expiração automática.
            </p>
          </div>

          <Card className="p-4 space-y-3">
            <form onSubmit={handleInvite} className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex-1">
                <Input
                  label="E-mail do convidado"
                  type="email"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder="colega@empresa.com"
                  required
                />
              </div>
              <div>
                <label className="mb-1.5 block text-sm font-medium text-[var(--text-primary)]">
                  Papel
                </label>
                <select
                  value={inviteRole}
                  onChange={(e) => setInviteRole(e.target.value)}
                  className="h-10 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                >
                  <option value="MEMBER">MEMBER</option>
                  <option value="ADMIN">ADMIN</option>
                  <option value="VIEWER">VIEWER</option>
                </select>
              </div>
              <Button type="submit" loading={createInvitation.isPending}>
                <UserPlus className="h-4 w-4" />
                Gerar convite
              </Button>
            </form>

            {lastInviteLink && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-sm)] border border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)] px-3 py-2 text-xs">
                <span className="truncate font-mono text-[var(--accent-primary)]">
                  {lastInviteLink}
                </span>
                <Button type="button" size="sm" variant="secondary" onClick={copyLink}>
                  {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  {copied ? "Copiado" : "Copiar link"}
                </Button>
              </div>
            )}
          </Card>

          {invitationsQuery.data && invitationsQuery.data.length > 0 && (
            <Card className="divide-y divide-[var(--border-subtle)]">
              {invitationsQuery.data.map((inv) => (
                <div
                  key={inv.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <Mail className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                    <div className="min-w-0">
                      <p className="truncate font-medium text-[var(--text-primary)]">{inv.email}</p>
                      <p className="text-xs text-[var(--text-muted)]">
                        Papel: {inv.role} · Status: {inv.status}
                      </p>
                    </div>
                  </div>
                  {inv.status === "PENDING" && (
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => revokeInvitation.mutate(inv.id)}
                    >
                      Revogar
                    </Button>
                  )}
                </div>
              ))}
            </Card>
          )}
        </section>
      )}

      {editing && (
        <MemberEditModal
          member={editing}
          isSelf={editing.user_id === user?.id}
          isAdmin={isAdmin}
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}
