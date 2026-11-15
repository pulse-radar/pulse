import { CheckCircle2, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { useAcceptInvitation, useInvitationInfo } from "@/features/teams/api";
import { ApiError } from "@/shared/lib/api-client";
import { Button, Card, Input, Skeleton, useToast } from "@/shared/ui";

export function AcceptInvitePage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token");
  const { toast } = useToast();

  const infoQuery = useInvitationInfo(token);
  const acceptInvite = useAcceptInvitation();

  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    acceptInvite.mutate(
      {
        token,
        full_name: fullName.trim() || undefined,
        password: password || undefined,
      },
      {
        onSuccess: () => {
          toast({ type: "success", title: "Convite aceito! Bem-vindo ao PULSE." });
          window.location.href = "/dashboard";
        },
        onError: (err) => {
          toast({
            type: "error",
            title: "Não foi possível aceitar o convite",
            description: err instanceof ApiError ? err.message : "Verifique os dados.",
          });
        },
      },
    );
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--bg-canvas)] p-4">
      <Card className="w-full max-w-md p-6 space-y-5">
        <div className="text-center">
          <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--accent-primary)] text-sm font-bold text-white">
            P
          </span>
          <h1 className="mt-3 text-lg font-semibold text-[var(--text-primary)]">
            Convite para o PULSE
          </h1>
        </div>

        {!token ? (
          <div className="space-y-3 text-center">
            <p className="text-sm text-[var(--state-overdue-fg)]">
              Token de convite ausente na URL.
            </p>
            <Link to="/login" className="text-sm font-medium text-[var(--accent-primary)] hover:underline">
              Ir para o login
            </Link>
          </div>
        ) : infoQuery.isLoading ? (
          <Skeleton className="h-36" />
        ) : infoQuery.isError || !infoQuery.data ? (
          <div className="space-y-3 text-center">
            <ShieldAlert className="mx-auto h-8 w-8 text-[var(--state-overdue-fg)]" />
            <p className="text-sm text-[var(--text-secondary)]">
              Convite inválido ou não encontrado.
            </p>
            <Link to="/login" className="text-sm font-medium text-[var(--accent-primary)] hover:underline">
              Ir para o login
            </Link>
          </div>
        ) : infoQuery.data.status !== "PENDING" ? (
          <div className="space-y-3 text-center">
            <ShieldAlert className="mx-auto h-8 w-8 text-[var(--state-tomorrow-fg)]" />
            <p className="text-sm text-[var(--text-secondary)]">
              Este convite está com status <strong>{infoQuery.data.status}</strong> e não pode mais ser usado.
            </p>
            <Link to="/login" className="text-sm font-medium text-[var(--accent-primary)] hover:underline">
              Ir para o login
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-3 text-xs space-y-1">
              <p className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                <CheckCircle2 className="h-4 w-4 text-[var(--state-completed-fg)]" />
                Organização: {infoQuery.data.organization_name}
              </p>
              <p className="text-[var(--text-secondary)]">E-mail: {infoQuery.data.email}</p>
              <p className="text-[var(--text-secondary)]">Papel: {infoQuery.data.role}</p>
            </div>

            <Input
              label="Nome completo"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Seu nome completo"
              required
            />

            <Input
              label="Senha (mínimo 8 caracteres)"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Crie uma senha forte"
              required
              minLength={8}
            />

            <Button type="submit" className="w-full" loading={acceptInvite.isPending}>
              Aceitar convite e entrar
            </Button>
          </form>
        )}
      </Card>
    </div>
  );
}

