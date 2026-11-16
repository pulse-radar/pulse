import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({
    user: { id: "u1", full_name: "Ana Souza", email: "ana@pulse.dev" },
    organization: { id: "o1", name: "Empresa", role: "ADMIN" },
  }),
}));

const pagamento = {
  id: "builtin:tarefa-pagamento",
  kind: "TASK",
  name: "Pagamento de fornecedor",
  description: "Conferir nota, aprovar, pagar.",
  color: "#0EA5E9",
  builtin: true,
  archived: false,
  duration_days: 1,
  items: [
    {
      title: "Pagamento de fornecedor",
      offset_days: 1,
      priority: "HIGH",
      checklist: ["Conferir nota fiscal", "Aprovação do gestor", "Efetuar pagamento", "Anexar comprovante"],
      required_checklist: ["Aprovação do gestor", "Anexar comprovante"],
    },
  ],
};
const meu = { ...pagamento, id: "c1", name: "Pagamento mensal", builtin: false };
const arquivado = { ...meu, id: "c2", name: "Antigo", archived: true };

describe("Modelos de tarefa em Nova tarefa", () => {
  it("creates the task from the template with checklist, keeping the chosen due date", async () => {
    const calls = mockFetch({
      "GET /api/v1/project-templates": () => [pagamento],
      "POST /api/v1/project-templates/instantiate-task": () => ({ task_id: "t9" }),
      "PATCH /api/v1/tasks/t9": () => ({ id: "t9", title: "Pagar gráfica", version: 2 }),
    });
    const { CreateTaskModal } = await import("@/features/tasks/CreateTaskModal");
    const onClose = vi.fn();
    renderWithProviders(<CreateTaskModal open onClose={onClose} />);

    await userEvent.click(await screen.findByRole("button", { name: "Pagamento de fornecedor" }));
    expect(screen.getByLabelText("Título *")).toHaveProperty("value", "Pagamento de fornecedor");
    expect(screen.getByLabelText("Prioridade")).toHaveProperty("value", "HIGH");
    expect(screen.getByText(/checklist de 4 itens \(2 obrigatórios para concluir\)/)).toBeTruthy();

    await userEvent.clear(screen.getByLabelText("Título *"));
    await userEvent.type(screen.getByLabelText("Título *"), "Pagar gráfica");
    await userEvent.type(screen.getByLabelText("Data de vencimento"), "2026-12-10");
    await userEvent.click(screen.getByRole("button", { name: "Criar do modelo" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const post = calls.find((c) => c.method === "POST")!;
    expect(post.body).toMatchObject({
      template_id: "builtin:tarefa-pagamento",
      title: "Pagar gráfica",
      start_date: "2026-12-09", // due date minus the template offset
      assignee_id: "u1",
      project_id: null,
    });
    expect(typeof (post.body as { request_id: string }).request_id).toBe("string");
    const patch = calls.find((c) => c.method === "PATCH")!;
    expect(new Date((patch.body as { due_at: string }).due_at).getDate()).toBe(10);
    expect(patch.body).not.toHaveProperty("priority"); // unchanged from the template
  }, 15000);

  it("unselecting the template goes back to a normal task", async () => {
    const calls = mockFetch({
      "GET /api/v1/project-templates": () => [pagamento],
      "POST /api/v1/tasks": () => ({ id: "t1", title: "Outra coisa" }),
    });
    const { CreateTaskModal } = await import("@/features/tasks/CreateTaskModal");
    renderWithProviders(<CreateTaskModal open onClose={vi.fn()} />);
    const chip = await screen.findByRole("button", { name: "Pagamento de fornecedor" });
    await userEvent.click(chip);
    await userEvent.click(chip);
    expect(screen.getByLabelText("Título *")).toHaveProperty("value", "");
    await userEvent.type(screen.getByLabelText("Título *"), "Outra coisa");
    await userEvent.click(screen.getByRole("button", { name: "Criar tarefa" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/api/v1/tasks"))).toBe(true));
    expect(calls.some((c) => c.url.includes("instantiate-task"))).toBe(false);
  });
});

describe("Gestão de modelos (Configurações)", () => {
  it("duplicates built-ins, archives and restores own templates", async () => {
    const calls = mockFetch({
      "GET /api/v1/project-templates?kind=TASK&include_archived=true": () => [meu, arquivado, pagamento],
      "GET /api/v1/project-templates?kind=TASK": () => [meu, pagamento],
      "GET /api/v1/project-templates": () => [],
      "POST /api/v1/project-templates/builtin%3Atarefa-pagamento/duplicate": () => ({ ...meu, id: "c3", name: "Cópia de Pagamento de fornecedor" }),
      "POST /api/v1/project-templates/c1/archive": () => ({ ...meu, archived: true }),
      "POST /api/v1/project-templates/c2/unarchive": () => ({ ...arquivado, archived: false }),
    });
    const { TemplatesManagerCard } = await import("./TemplatesManager");
    renderWithProviders(<TemplatesManagerCard />);

    expect(await screen.findByText("Nenhum modelo por aqui.")).toBeTruthy();
    await userEvent.click(screen.getByRole("tab", { name: "Tarefas" }));
    expect(await screen.findByText("Pagamento mensal")).toBeTruthy();
    // Built-ins: duplicate only
    expect(screen.queryByRole("button", { name: "Arquivar Pagamento de fornecedor" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Editar Pagamento de fornecedor" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Duplicar Pagamento de fornecedor" }));
    await userEvent.click(screen.getByRole("button", { name: "Arquivar Pagamento mensal" }));

    await userEvent.click(screen.getByLabelText("Mostrar arquivados"));
    await userEvent.click(await screen.findByRole("button", { name: "Restaurar Antigo" }));

    await waitFor(() => expect(calls.filter((c) => c.method === "POST")).toHaveLength(3));
    expect(calls.filter((c) => c.method === "POST").map((c) => c.url.split("/project-templates/")[1])).toEqual([
      "builtin%3Atarefa-pagamento/duplicate",
      "c1/archive",
      "c2/unarchive",
    ]);
  });

  it("edits the name of an own template", async () => {
    const calls = mockFetch({
      "PATCH /api/v1/project-templates/c1": () => ({ ...meu, name: "Pagamento dia 5" }),
      "GET /api/v1/project-templates": () => [{ ...meu, kind: "PROJECT" }],
    });
    const { TemplatesManagerCard } = await import("./TemplatesManager");
    renderWithProviders(<TemplatesManagerCard />);
    await userEvent.click(await screen.findByRole("button", { name: "Editar Pagamento mensal" }));
    await userEvent.clear(screen.getByLabelText("Nome do modelo"));
    await userEvent.type(screen.getByLabelText("Nome do modelo"), "Pagamento dia 5");
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toMatchObject({ name: "Pagamento dia 5" }));
  });
});
