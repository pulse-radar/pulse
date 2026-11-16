import { ArrowLeft, Printer } from "lucide-react";
import { useEffect, useMemo } from "react";
import { useSearchParams } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { useTasks } from "@/features/tasks/api";
import type { TaskItem, TaskPriority, TaskStatus } from "@/features/tasks/types";

const STATUS: Record<string, string> = {
  TODO: "A fazer",
  IN_PROGRESS: "Em andamento",
  IN_REVIEW: "Em revisão",
  BLOCKED: "Bloqueada",
  DONE: "Concluída",
  CANCELLED: "Cancelada",
};
const PRIORITY: Record<string, string> = { URGENT: "Urgente", HIGH: "Alta", MEDIUM: "Média", LOW: "Baixa" };
const ORDER = ["IN_PROGRESS", "TODO", "IN_REVIEW", "BLOCKED", "DONE", "CANCELLED"];

function due(t: TaskItem) {
  if (!t.due_at) return "—";
  const d = new Date(t.due_at);
  return t.due_has_time
    ? d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit", year: "2-digit" });
}

/** Clean A4 report of the filtered tasks; opens the print dialog ("Salvar como PDF"). */
export function PrintTasksPage() {
  const { organization } = useAuth();
  const [params] = useSearchParams();
  const deadline = params.get("deadline_state") ?? "";
  const title = params.get("title") || "Tarefas";
  const tasks = useTasks({
    status: (params.get("status") as TaskStatus) || "",
    priority: (params.get("priority") as TaskPriority) || "",
    project_id: params.get("project_id") || undefined,
    label_id: params.get("label_id") || undefined,
    assignee_id: params.get("assignee_id") || undefined,
    search: params.get("search") || undefined,
    assigned_to_me: params.get("assigned_to_me") === "true",
    limit: 200,
  });
  const items = useMemo(
    () => (tasks.data?.items ?? []).filter((t) => !deadline || t.deadline_state === deadline),
    [tasks.data, deadline],
  );
  const groups = useMemo(
    () => ORDER.map((s) => [s, items.filter((t) => t.status === s)] as const).filter(([, list]) => list.length > 0),
    [items],
  );
  const overdue = items.filter((t) => t.deadline_state === "OVERDUE").length;
  const done = items.filter((t) => t.status === "DONE").length;

  useEffect(() => {
    if (!tasks.isSuccess) return;
    document.title = `PULSE · ${title}`;
    const id = window.setTimeout(() => window.print(), 600);
    return () => window.clearTimeout(id);
  }, [tasks.isSuccess, title]);

  return (
    <div className="print-report mx-auto max-w-4xl bg-white p-6 text-[13px] text-neutral-900 print:max-w-none print:p-0">
      <style>{`@media print { @page { size: A4; margin: 14mm; } .no-print { display: none !important; } body { background: #fff !important; } }`}</style>
      <div className="no-print mb-4 flex flex-wrap gap-2">
        <button type="button" onClick={() => window.close()} className="inline-flex min-h-10 items-center gap-1.5 rounded border px-3 cursor-pointer">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Fechar
        </button>
        <button type="button" onClick={() => window.print()} className="inline-flex min-h-10 items-center gap-1.5 rounded bg-indigo-600 px-3 font-semibold text-white cursor-pointer">
          <Printer className="h-4 w-4" aria-hidden="true" /> Imprimir / Salvar como PDF
        </button>
      </div>

      <header className="mb-4 border-b-2 border-indigo-600 pb-3">
        <p className="text-[11px] font-semibold uppercase tracking-widest text-indigo-600">PULSE · {organization?.name}</p>
        <h1 className="text-2xl font-bold">{title}</h1>
        <p className="text-neutral-500">
          Gerado em {new Date().toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })} · {items.length} tarefa(s) ·{" "}
          {overdue} atrasada(s) · {done} concluída(s)
        </p>
      </header>

      {tasks.isLoading && <p>Carregando…</p>}
      {tasks.isError && <p>Não foi possível carregar as tarefas.</p>}
      {tasks.isSuccess && items.length === 0 && <p>Nenhuma tarefa com esses filtros.</p>}

      {groups.map(([status, list]) => (
        <section key={status} className="mb-5 break-inside-avoid-page">
          <h2 className="mb-1.5 text-sm font-bold uppercase tracking-wide text-neutral-600">
            {STATUS[status]} ({list.length})
          </h2>
          <div className="overflow-x-auto print:overflow-visible">
          <table className="w-full min-w-[560px] border-collapse print:min-w-0">
            <thead>
              <tr className="border-b border-neutral-300 text-left text-[11px] uppercase text-neutral-500">
                <th className="py-1 pr-2">Tarefa</th>
                <th className="py-1 pr-2">Responsável</th>
                <th className="py-1 pr-2">Projeto</th>
                <th className="py-1 pr-2">Prazo</th>
                <th className="py-1 pr-2">Prioridade</th>
                <th className="py-1 text-right">Progresso</th>
              </tr>
            </thead>
            <tbody>
              {list.map((t) => (
                <tr key={t.id} className="break-inside-avoid border-b border-neutral-200 align-top">
                  <td className="py-1.5 pr-2 font-medium">
                    {t.title}
                    {t.approval_status === "PENDING" && <span className="ml-1 text-[11px] text-indigo-600">(aguardando aprovação)</span>}
                  </td>
                  <td className="py-1.5 pr-2">{t.assignee?.full_name ?? "—"}</td>
                  <td className="py-1.5 pr-2">{t.project?.name ?? "—"}</td>
                  <td className={`py-1.5 pr-2 whitespace-nowrap ${t.deadline_state === "OVERDUE" ? "font-semibold text-red-600" : ""}`}>
                    {due(t)}
                    {t.deadline_state === "OVERDUE" && " · atrasada"}
                  </td>
                  <td className="py-1.5 pr-2">{PRIORITY[t.priority] ?? t.priority}</td>
                  <td className="py-1.5 text-right">{t.progress_percent != null ? `${t.progress_percent}%` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </section>
      ))}
      {(tasks.data?.total ?? 0) > 200 && (
        <p className="mt-2 text-[11px] text-neutral-500">Mostrando as 200 primeiras. Para a lista completa, use a exportação em Excel.</p>
      )}
    </div>
  );
}
