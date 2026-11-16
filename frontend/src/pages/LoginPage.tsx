import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, Eye, EyeOff, KeyRound, Lock, Mail } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { AuthError, AuthField, AuthItem, AuthShell, AuthSubmit } from "@/features/auth/AuthShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { resendLoginCode, useSignupOpen, type MfaChallenge } from "@/features/auth/api";
import { loginSchema, type LoginFormValues } from "@/features/auth/schemas";
import { ApiClientError } from "@/shared/lib/api-client";

export function LoginPage() {
  const { login, verifyMfa } = useAuth();
  const signupOpen = useSignupOpen();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = (location.state as { from?: string } | null)?.from ?? "/dashboard";

  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [challenge, setChallenge] = useState<MfaChallenge | null>(null);
  const [code, setCode] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "", rememberMe: true },
  });

  const onSubmit = async (values: LoginFormValues) => {
    setServerError(null);
    setIsSubmitting(true);
    try {
      const pending = await login({
        email: values.email,
        password: values.password,
        remember_me: values.rememberMe,
      });
      if (pending) {
        setChallenge(pending);
        setCode("");
        return;
      }
      navigate(redirectTo, { replace: true });
    } catch (err) {
      if (err instanceof ApiClientError) {
        setServerError(err.code === "INVALID_CREDENTIALS" ? "E-mail ou senha incorretos." : err.message);
      } else {
        setServerError("Não foi possível conectar ao servidor. Tente novamente.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const onVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!challenge || code.length !== 6) return;
    setServerError(null);
    setIsSubmitting(true);
    try {
      await verifyMfa(challenge.challenge_id, code);
      navigate(redirectTo, { replace: true });
    } catch (err) {
      setServerError(err instanceof ApiClientError ? err.message : "Não foi possível conectar ao servidor. Tente novamente.");
      if (err instanceof ApiClientError && err.code === "MFA_EXPIRED") setChallenge(null);
      setCode("");
    } finally {
      setIsSubmitting(false);
    }
  };

  const onResend = async () => {
    if (!challenge) return;
    setServerError(null);
    try {
      const next = await resendLoginCode(challenge.challenge_id);
      setChallenge(next);
      setNotice(`Novo código enviado para ${next.destination}.`);
    } catch (err) {
      setServerError(err instanceof ApiClientError ? err.message : "Tente novamente.");
    }
  };

  if (challenge) {
    return (
      <AuthShell
        eyebrow="Conta · Verificação"
        title="Digite o código"
        subtitle={`Enviamos um código de 6 dígitos para ${challenge.channel === "WHATSAPP" ? "o seu " : ""}${challenge.destination}.`}
      >
        <AuthError message={serverError} />
        {notice && <p className="mt-4 text-center text-xs text-cyan-300">{notice}</p>}
        <form onSubmit={onVerify} className="mt-7 space-y-5" noValidate>
          <AuthItem>
            <AuthField
              label="Código de verificação"
              icon={KeyRound}
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              autoFocus
              maxLength={6}
              placeholder="000000"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
            />
          </AuthItem>
          <AuthItem className="pt-1">
            <AuthSubmit loading={isSubmitting}>
              {isSubmitting ? "Verificando…" : "Entrar"}
            </AuthSubmit>
          </AuthItem>
        </form>
        <AuthItem className="mt-6 flex items-center justify-between text-xs">
          <button type="button" onClick={() => setChallenge(null)} className="text-slate-400 hover:text-white cursor-pointer">
            ← Voltar
          </button>
          <button type="button" onClick={onResend} className="font-medium text-cyan-300 hover:text-cyan-200 cursor-pointer">
            Reenviar código
          </button>
        </AuthItem>
      </AuthShell>
    );
  }

  return (
    <AuthShell eyebrow="Conta · Entrar" title="Bem-vindo de volta" subtitle="Entre para ver o que precisa da sua atenção hoje.">
      <AuthError message={serverError} />

      <form onSubmit={handleSubmit(onSubmit)} className="mt-7 space-y-5" noValidate>
        <AuthItem>
          <AuthField
            label="E-mail"
            icon={Mail}
            type="email"
            autoComplete="email"
            placeholder="nome@empresa.com"
            error={errors.email?.message}
            {...register("email")}
          />
        </AuthItem>

        <AuthItem>
          <AuthField
            label="Senha"
            icon={Lock}
            type={showPassword ? "text" : "password"}
            autoComplete="current-password"
            placeholder="Sua senha"
            error={errors.password?.message}
            trailing={
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Ocultar senha" : "Exibir senha"}
                aria-pressed={showPassword}
                className="mr-1.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-slate-400 transition-colors hover:bg-white/5 hover:text-white cursor-pointer"
              >
                {showPassword ? <EyeOff className="h-4 w-4" aria-hidden="true" /> : <Eye className="h-4 w-4" aria-hidden="true" />}
              </button>
            }
            {...register("password")}
          />
        </AuthItem>

        <AuthItem className="flex items-center justify-between">
          <label className="group inline-flex cursor-pointer select-none items-center gap-2.5 text-xs text-slate-400">
            <input type="checkbox" className="peer sr-only" {...register("rememberMe")} />
            <span
              aria-hidden="true"
              className="flex h-[18px] w-[18px] items-center justify-center rounded-md border border-white/20 bg-white/5 transition-colors peer-checked:border-indigo-400 peer-checked:bg-indigo-500 peer-focus-visible:ring-2 peer-focus-visible:ring-cyan-300 [&>svg]:opacity-0 peer-checked:[&>svg]:opacity-100"
            >
              <svg viewBox="0 0 12 12" className="h-3 w-3 text-white transition-opacity" fill="none">
                <path d="M2.5 6.2 5 8.5l4.5-5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </span>
            <span className="group-hover:text-slate-200">Manter conectado</span>
          </label>
          <Link to="/forgot-password" className="text-xs font-medium text-cyan-300 transition-colors hover:text-cyan-200">
            Esqueceu a senha?
          </Link>
        </AuthItem>

        <AuthItem className="pt-1">
          <AuthSubmit loading={isSubmitting}>
            {isSubmitting ? "Entrando…" : (
              <>
                Entrar <ArrowRight className="inline h-4 w-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
              </>
            )}
          </AuthSubmit>
        </AuthItem>
      </form>

      {signupOpen && (
        <AuthItem className="mt-8 border-t border-white/10 pt-6 text-center text-sm text-slate-400">
          Ainda não tem conta?{" "}
          <Link to="/register" className="font-semibold text-cyan-300 transition-colors hover:text-cyan-200">
            Criar espaço de trabalho
          </Link>
        </AuthItem>
      )}
    </AuthShell>
  );
}
