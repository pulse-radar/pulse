import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, Building2, Eye, EyeOff, Lock, Mail, ShieldCheck, User } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router-dom";

import { AuthError, AuthField, AuthItem, AuthShell, AuthSubmit } from "@/features/auth/AuthShell";
import { PasswordStrengthMeter } from "@/features/auth/PasswordStrength";
import { useAuth } from "@/features/auth/AuthProvider";
import { registerSchema, type RegisterFormValues } from "@/features/auth/schemas";
import { ApiClientError } from "@/shared/lib/api-client";

// Kept as a named export for existing imports/tests.
export { passwordStrength } from "@/features/auth/PasswordStrength";

export function RegisterPage() {
  const { register: registerAccount } = useAuth();
  const navigate = useNavigate();

  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { fullName: "", email: "", organizationName: "", password: "", confirmPassword: "" },
  });
  const password = watch("password");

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
        setServerError(err.code === "EMAIL_ALREADY_EXISTS" ? "Este e-mail já está cadastrado." : err.message);
      } else {
        setServerError("Não foi possível criar sua conta. Tente novamente.");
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

  return (
    <AuthShell eyebrow="Conta · Criar" title="Crie seu espaço" subtitle="Seu radar operacional pronto em menos de um minuto.">
      <AuthError message={serverError} />

      <form onSubmit={handleSubmit(onSubmit)} className="mt-7 space-y-4" noValidate>
        <AuthItem>
          <AuthField label="Nome completo" icon={User} autoComplete="name" placeholder="Seu nome" error={errors.fullName?.message} {...register("fullName")} />
        </AuthItem>
        <AuthItem>
          <AuthField label="E-mail" icon={Mail} type="email" autoComplete="email" placeholder="nome@empresa.com" error={errors.email?.message} {...register("email")} />
        </AuthItem>
        <AuthItem>
          <AuthField
            label="Espaço de trabalho / equipe"
            icon={Building2}
            placeholder="Ex.: Operações, Minha Equipe"
            error={errors.organizationName?.message}
            {...register("organizationName")}
          />
        </AuthItem>
        <AuthItem>
          <AuthField
            label="Senha"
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
            label="Confirmar senha"
            icon={ShieldCheck}
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            placeholder="Repita a senha"
            error={errors.confirmPassword?.message}
            {...register("confirmPassword")}
          />
        </AuthItem>

        <AuthItem className="pt-2">
          <AuthSubmit loading={isSubmitting}>
            {isSubmitting ? "Criando seu espaço…" : (
              <>
                Criar conta e entrar <ArrowRight className="inline h-4 w-4" aria-hidden="true" />
              </>
            )}
          </AuthSubmit>
        </AuthItem>
      </form>

      <AuthItem className="mt-8 border-t border-white/10 pt-6 text-center text-sm text-slate-400">
        Já possui uma conta?{" "}
        <Link to="/login" className="font-semibold text-cyan-300 transition-colors hover:text-cyan-200">
          Entrar
        </Link>
      </AuthItem>
    </AuthShell>
  );
}
