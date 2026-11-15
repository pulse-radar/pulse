import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Activity, AlertCircle, Eye, EyeOff } from "lucide-react";
import { motion } from "motion/react";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { loginSchema, type LoginFormValues } from "@/features/auth/schemas";
import { ApiClientError } from "@/shared/lib/api-client";
import { Button, Card, Input, ThemeToggle } from "@/shared/ui";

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
        if (err.code === "INVALID_CREDENTIALS") {
          setServerError("E-mail ou senha incorretos.");
        } else {
          setServerError(err.message);
        }
      } else {
        setServerError("Não foi possível conectar ao servidor. Tente novamente.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-dvh flex-col justify-between bg-[var(--bg-canvas)] px-4 py-6 sm:px-6">
      <div className="mx-auto flex w-full max-w-md items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-[var(--radius-sm)] bg-[var(--accent-primary)] text-white shadow-[var(--shadow-xs)]">
            <Activity className="h-5 w-5" aria-hidden="true" />
          </div>
          <span className="font-[var(--font-display)] text-lg font-extrabold tracking-tight">
            PULSE
          </span>
        </div>
        <ThemeToggle />
      </div>

      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.24 }}
        className="mx-auto my-8 w-full max-w-md"
      >
        <Card elevated className="p-6 sm:p-8">
          <div className="space-y-1.5">
            <h1 className="text-2xl font-bold text-[var(--text-primary)]">Entrar no PULSE</h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Acesse seu radar operacional de tarefas, prazos e projetos.
            </p>
          </div>

          {serverError && (
            <div
              role="alert"
              className="mt-4 flex items-start gap-2.5 rounded-[var(--radius-md)] border border-[var(--state-today-border)] bg-[var(--state-today-bg)] p-3 text-sm text-[var(--state-today-fg)]"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{serverError}</span>
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4" noValidate>
            <Input
              label="E-mail"
              type="email"
              autoComplete="email"
              placeholder="nome@empresa.com"
              error={errors.email?.message}
              {...register("email")}
            />

            <div className="relative">
              <Input
                label="Senha"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                placeholder="Sua senha"
                className="pr-11"
                error={errors.password?.message}
                {...register("password")}
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Ocultar senha" : "Exibir senha"}
                className="absolute right-2 top-[29px] flex h-9 w-9 items-center justify-center rounded-[var(--radius-xs)] text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
              >
                {showPassword ? (
                  <EyeOff className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
            </div>

            <div className="flex items-center justify-between gap-2 pt-1">
              <label className="inline-flex items-center gap-2 text-xs text-[var(--text-secondary)] cursor-pointer select-none">
                <input
                  type="checkbox"
                  className="h-4 w-4 rounded border-[var(--border-default)] accent-[var(--accent-primary)]"
                  {...register("rememberMe")}
                />
                <span>Manter sessão conectada</span>
              </label>
            </div>

            <Button type="submit" variant="primary" className="w-full" loading={isSubmitting}>
              Entrar
            </Button>
          </form>

          <p className="mt-4 text-center text-xs text-[var(--text-muted)]">
            Recuperação automática de senha será adicionada em uma próxima atualização.
          </p>

          <div className="mt-6 border-t border-[var(--border-subtle)] pt-5 text-center text-sm text-[var(--text-secondary)]">
            Ainda não tem conta?{" "}
            <Link
              to="/register"
              className="font-semibold text-[var(--accent-primary)] hover:underline"
            >
              Criar espaço de trabalho
            </Link>
          </div>
        </Card>
      </motion.div>

      <p className="text-center text-xs text-[var(--text-muted)]">
        PULSE · Você coloca o trabalho no PULSE. O PULSE garante que ele não passe batido.
      </p>
    </div>
  );
}

