import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowLeft, MailCheck, Mail, Send } from "lucide-react";
import { motion } from "motion/react";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";

import { requestPasswordReset } from "@/features/auth/api";
import { AuthError, AuthField, AuthItem, AuthShell, AuthSubmit } from "@/features/auth/AuthShell";
import { forgotPasswordSchema, type ForgotPasswordFormValues } from "@/features/auth/schemas";
import { ApiClientError } from "@/shared/lib/api-client";

export function ForgotPasswordPage() {
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ForgotPasswordFormValues>({ resolver: zodResolver(forgotPasswordSchema), defaultValues: { email: "" } });

  const onSubmit = async (values: ForgotPasswordFormValues) => {
    setServerError(null);
    setIsSubmitting(true);
    try {
      await requestPasswordReset(values.email);
      setSentTo(values.email);
    } catch (err) {
      setServerError(
        err instanceof ApiClientError ? err.message : "Não foi possível conectar ao servidor. Tente novamente.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <AuthShell
      eyebrow="Conta · Recuperar acesso"
      title={sentTo ? "Confira seu e-mail" : "Esqueceu a senha?"}
      subtitle={sentTo ? "O link chega em instantes. Verifique também a caixa de spam." : "Informe seu e-mail e enviaremos um link para criar uma nova senha."}
    >
      {sentTo ? (
        <AuthItem className="mt-7">
          <motion.div
            initial={{ opacity: 0, scale: 0.96 }}
            animate={{ opacity: 1, scale: 1 }}
            className="flex flex-col items-center rounded-2xl border border-emerald-400/25 bg-emerald-500/10 px-5 py-6 text-center"
            role="status"
          >
            <span className="flex h-12 w-12 items-center justify-center rounded-full bg-emerald-400/15 text-emerald-300">
              <MailCheck className="h-6 w-6" aria-hidden="true" />
            </span>
            <p className="mt-3 text-sm text-slate-200">
              Se existir uma conta para <strong className="break-all text-white">{sentTo}</strong>, você vai receber um link válido por 30 minutos.
            </p>
          </motion.div>
          <button
            type="button"
            onClick={() => setSentTo(null)}
            className="mt-5 w-full text-center text-sm text-slate-400 transition-colors hover:text-white cursor-pointer"
          >
            Não recebeu? Enviar novamente
          </button>
        </AuthItem>
      ) : (
        <>
          <AuthError message={serverError} />
          <form onSubmit={handleSubmit(onSubmit)} className="mt-7 space-y-5" noValidate>
            <AuthItem>
              <AuthField
                label="E-mail da conta"
                icon={Mail}
                type="email"
                autoComplete="email"
                placeholder="nome@empresa.com"
                error={errors.email?.message}
                {...register("email")}
              />
            </AuthItem>
            <AuthItem className="pt-1">
              <AuthSubmit loading={isSubmitting}>
                {isSubmitting ? "Enviando…" : (
                  <>
                    Enviar link <Send className="inline h-4 w-4" aria-hidden="true" />
                  </>
                )}
              </AuthSubmit>
            </AuthItem>
          </form>
        </>
      )}

      <AuthItem className="mt-8 border-t border-white/10 pt-6 text-center text-sm">
        <Link to="/login" className="inline-flex items-center gap-1.5 font-semibold text-cyan-300 transition-colors hover:text-cyan-200">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Voltar para o login
        </Link>
      </AuthItem>
    </AuthShell>
  );
}
