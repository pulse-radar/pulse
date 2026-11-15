import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Activity, AlertCircle, Eye, EyeOff } from "lucide-react";
import { motion } from "motion/react";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { registerSchema, type RegisterFormValues } from "@/features/auth/schemas";
import { ApiClientError } from "@/shared/lib/api-client";
import { Button, Card, Input, ThemeToggle } from "@/shared/ui";

export function RegisterPage() {
  const { register: registerAccount } = useAuth();
  const navigate = useNavigate();

  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      fullName: "",
      email: "",
      organizationName: "",
      password: "",
      confirmPassword: "",
    },
  });

  const onSubmit = async (values: RegisterFormValues) => {
    setServerError(null);
    setIsSubmitting(true);
    try {
      await registerAccount({
        full_name: values.fullName,
        email: values.email,
        password: values.password,
        organization_name: values.organizationName,
      });
      navigate("/dashboard", { replace: true });
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.code === "EMAIL_ALREADY_EXISTS") {
          setServerError("Este e-mail já está cadastrado.");
        } else {
          setServerError(err.message);
        }
      } else {
        setServerError("Não foi possível criar sua conta. Tente novamente.");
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
            <h1 className="text-2xl font-bold text-[var(--text-primary)]">
              Criar espaço de trabalho
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Configure sua conta e o espaço inicial da sua equipe.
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
              label="Nome completo"
              type="text"
              autoComplete="name"
              placeholder="Seu nome"
              error={errors.fullName?.message}
              {...register("fullName")}
            />

            <Input
              label="E-mail"
              type="email"
              autoComplete="email"
              placeholder="nome@empresa.com"
              error={errors.email?.message}
              {...register("email")}
            />

            <Input
              label="Nome do espaço de trabalho / equipe"
              type="text"
              placeholder="Ex.: Operações, Minha Equipe"
              error={errors.organizationName?.message}
              {...register("organizationName")}
            />

            <div className="relative">
              <Input
                label="Senha"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                placeholder="Mínimo 8 caracteres"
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

            <Input
              label="Confirmar senha"
              type={showPassword ? "text" : "password"}
              autoComplete="new-password"
              placeholder="Repita a senha"
              error={errors.confirmPassword?.message}
              {...register("confirmPassword")}
            />

            <Button type="submit" variant="primary" className="w-full" loading={isSubmitting}>
              Criar conta e entrar
            </Button>
          </form>

          <div className="mt-6 border-t border-[var(--border-subtle)] pt-5 text-center text-sm text-[var(--text-secondary)]">
            Já possui uma conta?{" "}
            <Link to="/login" className="font-semibold text-[var(--accent-primary)] hover:underline">
              Entrar
            </Link>
          </div>
        </Card>
      </motion.div>

      <p className="text-center text-xs text-[var(--text-muted)]">
        PULSE · Arquitetura multi-tenant segura
      </p>
    </div>
  );
}

