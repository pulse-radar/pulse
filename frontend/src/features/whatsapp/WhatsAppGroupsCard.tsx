import { Building2, FolderKanban, Plus, Send, Trash2, Users } from "lucide-react";
import { useState } from "react";

import { useProjects } from "@/features/tasks/api";
import { useTeams } from "@/features/teams/api";
import { ApiError } from "@/shared/lib/api-client";
import { Button, Card, Input, Skeleton, useToast } from "@/shared/ui";

import {
  useLinkWhatsAppGroup,
  useSendGroupDigestNow,
  useUnlinkWhatsAppGroup,
  useUpdateWhatsAppGroup,
  useWhatsAppGroups,
  type GroupTargetType,
  type WhatsAppGroupLink,
} from "./api";

const pad = (n: number) => String(n).padStart(2, "0");
const selectClass =
  "min-h-11 w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]";

function errorText(err: unknown) {
  return err instanceof ApiError ? err.message : "Tente novamente.";
}

/** Workspace admins: link WhatsApp groups to teams/projects for the daily deadline digest. */
export function WhatsAppGroupsCard({ available }: { available: boolean }) {
  const { toast } = useToast();
  const groups = useWhatsAppGroups(true);
  const teams = useTeams();
  const projects = useProjects();
  const link = useLinkWhatsAppGroup();
  const update = useUpdateWhatsAppGroup();
  const unlink = useUnlinkWhatsAppGroup();
  const sendNow = useSendGroupDigestNow();

  const [adding, setAdding] = useState(false);
  const [targetType, setTargetType] = useState<GroupTargetType>("TEAM");
  const [targetId, setTargetId] = useState("");
  const [invite, setInvite] = useState("");
  const [time, setTime] = useState("09:00");
  const [weekdaysOnly, setWeekdaysOnly] = useState(true);

  const linked = new Set((groups.data ?? []).map((g) => `${g.target_type}:${g.target_id}`));
  const options =
    targetType === "TEAM"
      ? (teams.data ?? []).map((t) => ({ id: t.id, name: t.name }))
      : (projects.data?.items ?? []).map((p) => ({ id: p.id, name: p.name }));
  const freeOptions = options.filter((o) => !linked.has(`${targetType}:${o.id}`));
  const isGeneral = targetType === "ORGANIZATION";
  const hasGeneral = (groups.data ?? []).some((g) => g.target_type === "ORGANIZATION");
  const TARGET_LABEL: Record<GroupTargetType, string> = { TEAM: "Time", PROJECT: "Projeto", ORGANIZATION: "Geral" };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const [h, m] = time.split(":").map(Number);
    link.mutate(
      { target_type: targetType, target_id: isGeneral ? undefined : targetId, invite_link: invite, digest_hour: h, digest_minute: m, weekdays_only: weekdaysOnly },
      {
        onSuccess: (g) => {
          toast({ type: "success", title: "Grupo conectado", description: `O PULSE entrou em "${g.group_name}".` });
          setAdding(false);
          setInvite("");
          setTargetId("");
        },
        onError: (err) => toast({ type: "error", title: "Não foi possível conectar o grupo", description: errorText(err) }),
      },
    );
  };

  const row = (g: WhatsAppGroupLink) => {
    const Icon = g.target_type === "TEAM" ? Users : g.target_type === "PROJECT" ? FolderKanban : Building2;
    return (
      <li key={g.id} className="rounded-[var(--radius-sm)] border border-[var(--border-subtle)] p-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
              <Icon className="h-4 w-4 shrink-0 text-[var(--accent-primary)]" aria-hidden="true" />
              <span className="truncate">
                {g.target_type === "ORGANIZATION"
                  ? "Geral · todos os times e projetos"
                  : `${TARGET_LABEL[g.target_type]} ${g.target_name ?? "(removido)"}`}
              </span>
            </p>
            <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
              Grupo “{g.group_name}” · resumo às {pad(g.digest_hour)}:{pad(g.digest_minute)}
              {g.weekdays_only ? " (seg a sex)" : " (todos os dias)"}
            </p>
            {g.last_error && <p className="mt-1 text-xs text-[var(--state-overdue-fg)]">{g.last_error}</p>}
          </div>
          <label className="flex cursor-pointer items-center gap-2 text-xs text-[var(--text-secondary)]">
            <input
              type="checkbox"
              checked={g.enabled}
              onChange={(e) => update.mutate({ id: g.id, enabled: e.target.checked })}
              className="accent-[var(--accent-primary)]"
            />
            Ativo
          </label>
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          <Button
            type="button"
            size="sm"
            variant="secondary"
            disabled={!available}
            loading={sendNow.isPending && sendNow.variables === g.id}
            onClick={() =>
              sendNow.mutate(g.id, {
                onSuccess: () => toast({ type: "success", title: "Resumo enviado ao grupo" }),
                onError: (err) => toast({ type: "error", title: "Falha no envio", description: errorText(err) }),
              })
            }
          >
            <Send className="h-3.5 w-3.5" aria-hidden="true" />
            Enviar resumo agora
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            loading={unlink.isPending && unlink.variables === g.id}
            onClick={() => {
              if (window.confirm(`Desligar o grupo "${g.group_name}"? O número do PULSE sai do grupo.`)) {
                unlink.mutate(g.id, { onError: (err) => toast({ type: "error", title: "Erro", description: errorText(err) }) });
              }
            }}
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            Desligar
          </Button>
        </div>
      </li>
    );
  };

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-bold">Grupos do WhatsApp</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Um resumo diário com o que está atrasado, vence hoje e nos próximos 3 dias, direto no grupo da equipe.
          </p>
        </div>
        {!adding && (
          <Button type="button" size="sm" onClick={() => setAdding(true)} disabled={!available}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Conectar grupo
          </Button>
        )}
      </div>

      {!available && (
        <p className="mt-3 rounded-[var(--radius-sm)] bg-[var(--state-today-bg)] px-3 py-2 text-xs text-[var(--state-today-fg)]">
          O WhatsApp do PULSE está desconectado no momento. Os resumos voltam assim que ele reconectar.
        </p>
      )}

      {adding && (
        <form onSubmit={submit} className="mt-4 space-y-3 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="wa-target-type" className="text-xs font-medium text-[var(--text-secondary)]">
                Ligar a
              </label>
              <select
                id="wa-target-type"
                className={selectClass}
                value={targetType}
                onChange={(e) => {
                  setTargetType(e.target.value as GroupTargetType);
                  setTargetId("");
                }}
              >
                <option value="TEAM">Time</option>
                <option value="PROJECT">Projeto</option>
                <option value="ORGANIZATION" disabled={hasGeneral}>
                  Geral (todos os times e projetos){hasGeneral ? " · já conectado" : ""}
                </option>
              </select>
            </div>
            {isGeneral ? (
              <p className="self-end rounded-[var(--radius-sm)] bg-[var(--bg-surface)] px-3 py-2.5 text-xs text-[var(--text-secondary)]">
                Ideal para o grupo de gestores: o resumo traz as tarefas de todos os times e projetos, com o nome
                de cada um.
              </p>
            ) : (
            <div className="flex flex-col gap-1.5">
              <label htmlFor="wa-target" className="text-xs font-medium text-[var(--text-secondary)]">
                {targetType === "TEAM" ? "Qual time" : "Qual projeto"}
              </label>
              <select id="wa-target" className={selectClass} value={targetId} onChange={(e) => setTargetId(e.target.value)}>
                <option value="">Selecione…</option>
                {freeOptions.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name}
                  </option>
                ))}
              </select>
              {options.length === 0 && (
                <p className="text-xs text-[var(--text-muted)]">
                  Nenhum {targetType === "TEAM" ? "time" : "projeto"} cadastrado ainda. Crie em{" "}
                  {targetType === "TEAM" ? "Times" : "Projetos"} ou use “Geral”.
                </p>
              )}
            </div>
            )}
          </div>
          <Input
            label="Link de convite do grupo"
            placeholder="https://chat.whatsapp.com/…"
            value={invite}
            onChange={(e) => setInvite(e.target.value)}
            helperText="No grupo: toque no nome → Convidar via link → Copiar link. O número do PULSE entra sozinho."
          />
          <div className="grid gap-3 sm:grid-cols-2 sm:items-end">
            <Input label="Horário do resumo" type="time" value={time} onChange={(e) => setTime(e.target.value)} />
            <label className="flex min-h-11 cursor-pointer items-center gap-2.5 text-sm text-[var(--text-primary)]">
              <input
                type="checkbox"
                checked={weekdaysOnly}
                onChange={(e) => setWeekdaysOnly(e.target.checked)}
                className="accent-[var(--accent-primary)]"
              />
              Só em dias úteis (seg a sex)
            </label>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setAdding(false)}>
              Cancelar
            </Button>
            <Button type="submit" loading={link.isPending} disabled={(!isGeneral && !targetId) || invite.trim().length < 10 || !time}>
              Conectar grupo
            </Button>
          </div>
        </form>
      )}

      <div className="mt-4">
        {groups.isLoading ? (
          <Skeleton className="h-16" />
        ) : (groups.data ?? []).length === 0 ? (
          !adding && <p className="text-sm text-[var(--text-muted)]">Nenhum grupo conectado ainda.</p>
        ) : (
          <ul className="space-y-2">{(groups.data ?? []).map(row)}</ul>
        )}
      </div>
    </Card>
  );
}
