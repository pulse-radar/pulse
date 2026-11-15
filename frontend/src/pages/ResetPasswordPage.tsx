import { useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, CheckCircle2, Eye, EyeOff, Link2Off, Lock, ShieldCheck } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { resetPassword, validateResetToken } from "@/features/auth/api";
import { AuthError, AuthField, AuthItem, AuthShell, AuthSubmit } from "@/features/auth/AuthShell";
import { PasswordStrengthMeter } from "@/features/auth/PasswordStrength";
import { resetPasswordSchema, type ResetPasswordFormValues } from "@/features/auth/schemas";
import { ApiClientError } from "@/shared/lib/api-client";
import { Skeleton } from "@/shared/ui";

type Phase = "checking" | "invalid" | "form" | "done";

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get("token") ?? "";
  const [phase, setPhase] = useState<Phase>(token ? "checking" : "invalid");
  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors },
  } = useForm<ResetPasswordFormValues>({ resolver: zodResolver(resetPasswordSchema), defaultValues: { password: "", confirmPassword: "" } });
  const password = watch("password");

  useEffect(() => {
    if (!token) return;
    let active = true;
    validateResetToken(token)
      .then((r) => active && setPhase(r.valid ? "form" : "invalid"))
      .catch(() => active && setPhase("form")); // network hiccup: let the submit report errors
    return () => {
      active = false;
    };
  }, [token]);

  const onSubmit = async (values: ResetPasswordFormValues) => {
    setServerError(null);
    setIsSubmitting(true);
    try {
      await resetPassword(token, values.password);
      setPhase("done");
      window.setTimeout(() => navigate("/login", { replace: true }), 2500);
    } catch (err) {
      if (err instanceof ApiClientError && err.code === "RESET_TOKEN_INVALID") {
        setPhase("invalid");
      } else {
        setServerError(err instanceof ApiClientError ? err.message : "Não foi possível redefinir a senha. Tente novamente.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const toggle = (
    <button
      type="button"
      onClick={() => setShowPassword((prev) => !prev)}
      aria-label={showPassword ? "Ocultar senha" : "Exibir senha"}
      aria-pressed={showPassword}
      className="mr-1.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-slate-400 transition-colors hover:bg-white/5 hover:text-white cursor-pointer"
    >
      {showPassword ? <EyeOff className="h-4 w-4" aria-hidden="true" /> : <Eye className="h-4 w-4" aria-hidden="true" />}
    </button>
  );

  const copy = {
    checking: { title: "Verificando o link…", subtitle: "Só um instante." },
    invalid: { title: "Link inválido ou expirado", subtitle: "Por segurança, cada link vale 30 minutos e funciona uma única vez." },
    form: { title: "Crie uma nova senha", subtitle: "Ao salvar, todas as sessões abertas da sua conta serão encerradas." },
    done: { title: "Senha redefinida", subtitle: "Tudo certo! Levando você para o login…" },
  }[phase];

  return (
    <AuthShell eyebrow="Conta · Nova senha" title={copy.title} subtitle={copy.subtitle}>
      {phase === "checking" && (
        <AuthItem className="mt-7 space-y-3">
          <Skeleton className="h-12 w-full rounded-2xl" />
          <Skeleton className="h-12 w-full rounded-2xl" />
        </AuthItem>
      )}

      {phase === "invalid" && (
        <AuthItem className="mt-7">
          <div role="alert" className="flex flex-col items-center rounded-2xl border border-rose-400/25 bg-rose-500/10 px-5 py-6 text-center">
            <span className="flex h-12 w-12 items-center justify-center rounded-full bg-rose-400/15 text-rose-300">
              <Link2Off className="h-6 w-6" aria-hidden="true" />
            </span>
            <p className="mt-3 text-sm text-slate-200">Peça um novo link para continuar.</p>
          </div>
          <Link
            to="/forgot-password"
            className="mt-5 flex h-12 w-full items-center justify-center gap-2 rounded-2xl bg-[linear-gradient(90deg,#6366f1_0%,#7c3aed_45%,#06b6d4_100%)] text-[15px] font-semibold text-white shadow-[0_12px_40px_-10px_rgba(99,102,241,0.9)]"
          >
            Solicitar novo link <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </AuthItem>
      )}

      {phase === "form" && (
        <>
          <AuthError message={serverError} />
          <form onSubmit={handleSubmit(onSubmit)} className="mt-7 space-y-4" noValidate>
            <AuthItem>
              <AuthField
                label="Nova senha"
                icon={Lock}
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                placeholder="Mínimo 8 caracteres"
                error={errors.password?.message}
                trailing={toggle}
                {...register("password")}
              />
              <PasswordStrengthMeter password={password} />
            </AuthItem>
            <AuthItem>
              <AuthField
                label="Confirmar nova senha"
                icon={ShieldCheck}
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                placeholder="Repita a senha"
                error={errors.confirmPassword?.message}
                {...register("confirmPassword")}
              />
            </AuthItem>
            <AuthItem className="pt-2">
              <AuthSubmit loading={isSubmitting}>{isSubmitting ? "Salvando…" : "Salvar nova senha"}</AuthSubmit>
            </AuthItem>
          </form>
        </>
      )}

      {phase === "done" && (
        <AuthItem className="mt-7">
          <div role="status" className="flex flex-col items-center rounded-2xl border border-emerald-400/25 bg-emerald-500/10 px-5 py-6 text-center">
            <CheckCircle2 className="h-10 w-10 text-emerald-300" aria-hidden="true" />
            <p className="mt-3 text-sm text-slate-200">Entre com a sua nova senha.</p>
          </div>
        </AuthItem>
      )}

      <AuthItem className="mt-8 border-t border-white/10 pt-6 text-center text-sm text-slate-400">
        Lembrou a senha?{" "}
        <Link to="/login" className="font-semibold text-cyan-300 transition-colors hover:text-cyan-200">
          Entrar
        </Link>
      </AuthItem>
    </AuthShell>
  );
}
