import { Camera, CheckCircle2, Clock, MessageCircle, Send, Trash2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import type { OrganizationMember } from "@/features/tasks/types";
import { ApiError } from "@/shared/lib/api-client";
import { Button, Input, UserAvatar, useToast } from "@/shared/ui";

import { useRemoveMemberAvatar, useResendMemberWhatsApp, useUpdateMemberProfile, useUploadMemberAvatar } from "./api";

const errorText = (err: unknown) => (err instanceof ApiError ? err.message : "Tente novamente.");

export function WhatsAppStatusBadge({ status }: { status?: OrganizationMember["whatsapp_status"] }) {
  if (status === "confirmed")
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-[var(--state-completed-bg)] px-2 py-0.5 text-[11px] font-semibold text-[var(--state-completed-fg)]">
        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
        WhatsApp ativo
      </span>
    );
  if (status === "pending")
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-[var(--state-today-bg)] px-2 py-0.5 text-[11px] font-semibold text-[var(--state-today-fg)]">
        <Clock className="h-3 w-3" aria-hidden="true" />
        Aguardando “SIM”
      </span>
    );
  return null;
}

const formatPhone = (digits?: string | null) => {
  if (!digits) return "";
  const d = digits.startsWith("55") && digits.length >= 12 ? digits.slice(2) : digits;
  if (d.length === 11) return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
  if (d.length === 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
  return `+${digits}`;
};

/** Edit a member's profile. Admins edit anyone; a person edits themselves (WhatsApp via code). */
export function MemberEditModal({
  member,
  isSelf,
  isAdmin,
  onClose,
}: {
  member: OrganizationMember;
  isSelf: boolean;
  isAdmin: boolean;
  onClose: () => void;
}) {
  const { toast } = useToast();
  const update = useUpdateMemberProfile();
  const upload = useUploadMemberAvatar();
  const removeAvatar = useRemoveMemberAvatar();
  const resend = useResendMemberWhatsApp();
  const fileRef = useRef<HTMLInputElement>(null);

  const [fullName, setFullName] = useState(member.full_name);
  const [phone, setPhone] = useState(formatPhone(member.phone));
  const [department, setDepartment] = useState(member.department ?? "");
  const [whatsapp, setWhatsapp] = useState(formatPhone(member.whatsapp));
  const [avatar, setAvatar] = useState(member.avatar_url);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const canSetWhatsapp = isAdmin && !isSelf;
  const originalWhatsapp = formatPhone(member.whatsapp);

  const save = (e: React.FormEvent) => {
    e.preventDefault();
    const payload: Record<string, string> = {};
    if (fullName.trim() !== member.full_name) payload.full_name = fullName.trim();
    if (phone !== formatPhone(member.phone)) payload.phone = phone;
    if (department.trim() !== (member.department ?? "")) payload.department = department.trim();
    if (canSetWhatsapp && whatsapp !== originalWhatsapp) payload.whatsapp = whatsapp;
    if (Object.keys(payload).length === 0) {
      onClose();
      return;
    }
    update.mutate(
      { userId: member.user_id, payload },
      {
        onSuccess: (res) => {
          if (res.invite_sent === true) {
            toast({
              type: "success",
              title: "Dados salvos",
              description: `Enviamos um WhatsApp para ${fullName.split(" ")[0]} confirmar com “SIM”.`,
            });
          } else if (res.invite_sent === false) {
            toast({
              type: "info",
              title: "Dados salvos",
              description: "O WhatsApp do PULSE está desconectado: reenvie a confirmação depois.",
            });
          } else {
            toast({ type: "success", title: "Dados salvos" });
          }
          onClose();
        },
        onError: (err) => toast({ type: "error", title: "Não foi possível salvar", description: errorText(err) }),
      },
    );
  };

  const pickPhoto = (file: File | undefined) => {
    if (!file) return;
    upload.mutate(
      { userId: member.user_id, file },
      {
        onSuccess: (m) => {
          setAvatar(m.avatar_url);
          toast({ type: "success", title: "Foto atualizada" });
        },
        onError: (err) => toast({ type: "error", title: "Foto não enviada", description: errorText(err) }),
      },
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-0 backdrop-blur-sm sm:items-center sm:p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="member-edit-title"
        onClick={(e) => e.stopPropagation()}
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-[var(--radius-lg)] border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-5 shadow-[var(--shadow-lg)] sm:max-w-lg sm:rounded-[var(--radius-lg)]"
      >
        <div className="flex items-start justify-between gap-3">
          <h2 id="member-edit-title" className="text-base font-bold">
            {isSelf ? "Editar meu perfil" : `Editar ${member.full_name.split(" ")[0]}`}
          </h2>
          <button type="button" onClick={onClose} aria-label="Fechar" className="rounded p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-4 flex items-center gap-4">
          <UserAvatar name={fullName} url={avatar} size={72} />
          <div className="flex flex-wrap gap-2">
            <input
              ref={fileRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="hidden"
              data-testid="avatar-input"
              onChange={(e) => {
                pickPhoto(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <Button type="button" size="sm" variant="secondary" loading={upload.isPending} onClick={() => fileRef.current?.click()}>
              <Camera className="h-4 w-4" aria-hidden="true" />
              {avatar ? "Trocar foto" : "Adicionar foto"}
            </Button>
            {avatar && (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                loading={removeAvatar.isPending}
                onClick={() =>
                  removeAvatar.mutate(member.user_id, {
                    onSuccess: () => setAvatar(null),
                    onError: (err) => toast({ type: "error", title: "Erro", description: errorText(err) }),
                  })
                }
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
                Remover
              </Button>
            )}
          </div>
        </div>

        <form onSubmit={save} className="mt-5 space-y-3" noValidate>
          <Input label="Nome completo" value={fullName} onChange={(e) => setFullName(e.target.value)} autoComplete="name" />
          <Input label="E-mail" value={member.email} disabled helperText="O e-mail é o login e não pode ser alterado aqui." />
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Telefone" type="tel" placeholder="(11) 3456-7890" value={phone} onChange={(e) => setPhone(e.target.value)} />
            <Input label="Setor" placeholder="Ex.: Comercial" value={department} onChange={(e) => setDepartment(e.target.value)} />
          </div>

          <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2 text-sm font-semibold">
                <MessageCircle className="h-4 w-4 text-emerald-500" aria-hidden="true" />
                WhatsApp
              </span>
              <WhatsAppStatusBadge status={member.whatsapp_status} />
            </div>
            {canSetWhatsapp ? (
              <>
                <div className="mt-2">
                  <Input
                    label="Número do WhatsApp"
                    type="tel"
                    placeholder="(11) 98765-4321"
                    value={whatsapp}
                    onChange={(e) => setWhatsapp(e.target.value)}
                    helperText="A pessoa recebe uma mensagem e confirma respondendo “SIM”. Deixe vazio para remover."
                  />
                </div>
                {member.whatsapp_status === "pending" && (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    className="mt-1"
                    loading={resend.isPending}
                    onClick={() =>
                      resend.mutate(member.user_id, {
                        onSuccess: (r) =>
                          toast({
                            type: r.invite_sent ? "success" : "info",
                            title: r.invite_sent ? "Confirmação reenviada" : "WhatsApp do PULSE desconectado",
                          }),
                        onError: (err) => toast({ type: "error", title: "Erro", description: errorText(err) }),
                      })
                    }
                  >
                    <Send className="h-3.5 w-3.5" aria-hidden="true" />
                    Reenviar confirmação
                  </Button>
                )}
              </>
            ) : isSelf ? (
              <p className="mt-2 text-xs text-[var(--text-secondary)]">
                Seu número é confirmado por código em{" "}
                <Link to="/profile" onClick={onClose} className="font-semibold text-[var(--accent-primary)]">
                  Meu perfil
                </Link>
                .
              </p>
            ) : (
              <p className="mt-2 text-xs text-[var(--text-secondary)]">Somente administradores alteram o WhatsApp.</p>
            )}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancelar
            </Button>
            <Button type="submit" loading={update.isPending}>
              Salvar
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
