import { useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Activity, Database, Layers, RefreshCw, Server, ShieldAlert } from "lucide-react";
import { motion } from "motion/react";
import { useForm } from "react-hook-form";

import { loginSchema, type LoginFormValues } from "@/features/auth/schemas";
import { useSystemHealth, useSystemReadiness } from "@/features/health/api";
import { BREAKPOINTS } from "@/shared/config/breakpoints";
import {
  Button,
  Card,
  DeadlineBadge,
  Input,
  Skeleton,
  ThemeToggle,
  type DeadlineState,
} from "@/shared/ui";

const DEADLINE_STATES: DeadlineState[] = [
  "NORMAL",
  "ATTENTION",
  "UPCOMING",
  "TOMORROW",
  "TODAY",
  "OVERDUE",
  "COMPLETED",
];

function getBreakpointLabel(width: number): string {
  if (width >= BREAKPOINTS.ultrawide) return "1920px+ (Ultrawide)";
  if (width >= BREAKPOINTS.wide) return "1440px (Wide)";
  if (width >= BREAKPOINTS.desktop) return "1280px (Desktop)";
  if (width >= BREAKPOINTS.laptop) return "1024px (Laptop)";
  if (width >= BREAKPOINTS.tablet) return "768px (Tablet)";
  if (width >= BREAKPOINTS.mobileLg) return "430px (Mobile L)";
  if (width >= BREAKPOINTS.mobileMd) return "390px (Mobile M)";
  return "360px (Mobile S)";
}

export function FoundationPage() {
  const health = useSystemHealth();
  const readiness = useSystemReadiness();
  const [viewportWidth, setViewportWidth] = useState<number>(() =>
    typeof window !== "undefined" ? window.innerWidth : 1280,
  );
  const [validationMessage, setValidationMessage] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    mode: "onChange",
  });

  useEffect(() => {
    const onResize = () => setViewportWidth(window.innerWidth);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const handleRefreshStatus = () => {
    void health.refetch();
    void readiness.refetch();
  };

  const onValidateSpecimen = (values: LoginFormValues) => {
    setValidationMessage(`Validação Zod concluída para ${values.email}.`);
  };

  return (
    <div className="min-h-dvh bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <header className="sticky top-0 z-[var(--z-sticky)] border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-[var(--radius-sm)] bg-[var(--accent-primary)] text-white shadow-[var(--shadow-xs)]">
              <Activity className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-[var(--font-display)] text-base font-bold tracking-tight">
                  PULSE
                </span>
                <span className="rounded-[var(--radius-full)] border border-[var(--border-default)] px-2 py-0.5 font-mono text-[11px] text-[var(--text-secondary)]">
                  v0.1.0 Foundation
                </span>
              </div>
              <p className="text-xs text-[var(--text-secondary)]">
                Radar operacional para tarefas, prazos, projetos e risco
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <span className="hidden rounded-[var(--radius-sm)] bg-[var(--bg-surface-muted)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-secondary)] sm:inline-flex">
              {viewportWidth}px · {getBreakpointLabel(viewportWidth)}
            </span>
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-6 sm:px-6 sm:py-8">
        <motion.section
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.24 }}
          className="grid gap-4 md:grid-cols-2"
        >
          <Card elevated>
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  <Server className="h-4 w-4" aria-hidden="true" />
                  <span>Status da API</span>
                </div>
                <h2 className="mt-1 text-lg font-bold">Backend & Infraestrutura</h2>
              </div>
              <Button
                variant="secondary"
                size="sm"
                onClick={handleRefreshStatus}
                loading={health.isFetching || readiness.isFetching}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Verificar</span>
              </Button>
            </div>

            <div className="mt-5 space-y-3">
              {health.isLoading || readiness.isLoading ? (
                <div className="space-y-2.5">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                </div>
              ) : health.isError ? (
                <div
                  role="alert"
                  className="flex items-start gap-3 rounded-[var(--radius-md)] border border-[var(--state-today-border)] bg-[var(--state-today-bg)] p-3.5 text-sm text-[var(--state-today-fg)]"
                >
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <div>
                    <p className="font-semibold">Backend indisponível no momento</p>
                    <p className="mt-0.5 text-xs opacity-90">
                      Inicie a API FastAPI ou o Docker Compose e clique em Verificar.
                    </p>
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                  <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-3">
                    <span className="text-xs text-[var(--text-muted)]">API</span>
                    <p className="mt-1 font-mono text-sm font-semibold text-[var(--state-normal-fg)]">
                      {health.data?.status.toUpperCase()} ({health.data?.environment})
                    </p>
                  </div>
                  <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-3">
                    <span className="flex items-center gap-1 text-xs text-[var(--text-muted)]">
                      <Database className="h-3 w-3" aria-hidden="true" /> PostgreSQL
                    </span>
                    <p
                      className={
                        readiness.data?.database === "up"
                          ? "mt-1 font-mono text-sm font-semibold text-[var(--state-normal-fg)]"
                          : "mt-1 font-mono text-sm font-semibold text-[var(--state-today-fg)]"
                      }
                    >
                      {readiness.data?.database.toUpperCase() ?? "DOWN"}
                    </p>
                  </div>
                  <div className="rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] p-3">
                    <span className="text-xs text-[var(--text-muted)]">Redis</span>
                    <p
                      className={
                        readiness.data?.redis === "up"
                          ? "mt-1 font-mono text-sm font-semibold text-[var(--state-normal-fg)]"
                          : "mt-1 font-mono text-sm font-semibold text-[var(--state-upcoming-fg)]"
                      }
                    >
                      {readiness.data?.redis.toUpperCase() ?? "DOWN"}
                    </p>
                  </div>
                </div>
              )}
            </div>
          </Card>

          <Card elevated>
            <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
              <Layers className="h-4 w-4" aria-hidden="true" />
              <span>Design System · Estados de Prazo</span>
            </div>
            <h2 className="mt-1 text-lg font-bold">Semântica Visual & Urgência</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Cada estado combina cor semântica, ícone, texto e pulsação calibrada para{" "}
              <span className="font-medium text-[var(--text-primary)]">Hoje</span> e{" "}
              <span className="font-medium text-[var(--text-primary)]">Atrasado</span>.
            </p>

            <div className="mt-5 flex flex-wrap gap-2.5">
              {DEADLINE_STATES.map((state) => (
                <DeadlineBadge key={state} state={state} />
              ))}
            </div>
          </Card>
        </motion.section>

        <section className="grid gap-4 md:grid-cols-2">
          <Card>
            <h2 className="text-base font-bold">Validação de Formulário (React Hook Form + Zod)</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Base pronta para o fluxo de autenticação da próxima etapa.
            </p>
            <form
              onSubmit={handleSubmit(onValidateSpecimen)}
              className="mt-4 flex flex-col gap-3.5"
              noValidate
            >
              <Input
                label="E-mail"
                type="email"
                placeholder="nome@empresa.com"
                error={errors.email?.message}
                {...register("email")}
              />
              <Input
                label="Senha"
                type="password"
                placeholder="Mínimo 8 caracteres"
                error={errors.password?.message}
                {...register("password")}
              />
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Button type="submit" variant="primary">
                  Validar Schema
                </Button>
                {validationMessage && (
                  <span className="text-xs font-medium text-[var(--state-normal-fg)]">
                    {validationMessage}
                  </span>
                )}
              </div>
            </form>
          </Card>

          <Card>
            <h2 className="text-base font-bold">Matriz de Breakpoints Responsivos</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Viewport atual:{" "}
              <span className="font-mono font-semibold text-[var(--text-primary)]">
                {viewportWidth}px ({getBreakpointLabel(viewportWidth)})
              </span>
            </p>
            <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {Object.entries(BREAKPOINTS).map(([name, px]) => {
                const reached = viewportWidth >= px;
                return (
                  <div
                    key={name}
                    className={
                      reached
                        ? "rounded-[var(--radius-sm)] border border-[var(--state-normal-border)] bg-[var(--state-normal-bg)] px-3 py-2"
                        : "rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface-muted)] px-3 py-2 opacity-70"
                    }
                  >
                    <div className="font-mono text-xs font-semibold">{px}px</div>
                    <div className="text-[11px] text-[var(--text-secondary)]">{name}</div>
                  </div>
                );
              })}
            </div>
          </Card>
        </section>
      </main>
    </div>
  );
}

