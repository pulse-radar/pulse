import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, Eye, EyeOff, Lock, Mail } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { AuthError, AuthField, AuthItem, AuthShell, AuthSubmit } from "@/features/auth/AuthShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { loginSchema, type LoginFormValues } from "@/features/auth/schemas";
import { ApiClientError } from "@/shared/lib/api-client";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = (location.state as { from?: string } | null)?.from ?? "/dashboard";

  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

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
      await login({
        email: values.email,
        password: values.password,
        remember_me: values.rememberMe,
      });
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

      <AuthItem className="mt-8 border-t border-white/10 pt-6 text-center text-sm text-slate-400">
        Ainda não tem conta?{" "}
        <Link to="/register" className="font-semibold text-cyan-300 transition-colors hover:text-cyan-200">
          Criar espaço de trabalho
        </Link>
      </AuthItem>
    </AuthShell>
  );
}
