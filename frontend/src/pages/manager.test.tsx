import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({ user: { id: "u1", full_name: "Gestor" }, organization: { id: "o1", name: "Empresa", role: "OWNER" } }),
}));

const person = (over: Record<string, unknown>) => ({
  user_id: "x",
  full_name: "X",
  avatar_url: null,
  department: null,
  open: 0,
  overdue: 0,
  due_today: 0,
  due_7d: 0,
  later: 0,
  blocked: 0,
  done_7d: 0,
  done_30d_with_due: 0,
  on_time_30d: 0,
  punctuality: null,
  load: "ok",
  ...over,
});

describe("Painel do gestor", () => {
  it("shows load badges, bars with labels and a table view", async () => {
    mockFetch({
      "GET /api/v1/dashboard/team": () => ({
        generated_at: new Date().toISOString(),
        timezone: "America/Sao_Paulo",
        average_open: 3,
        totals: person({ user_id: null, full_name: "Total", open: 7, overdue: 3, done_7d: 2, punctuality: 50 }),
        people: [
          person({ user_id: "a", full_name: "Ana Souza", department: "Comercial", open: 5, overdue: 3, due_7d: 1, later: 1, load: "overloaded" }),
          person({ user_id: "b", full_name: "Bruno Lima", open: 1, due_7d: 1, done_7d: 2, punctuality: 50 }),
          person({ user_id: null, full_name: "Sem responsável", open: 1, due_7d: 1, load: "attention" }),
        ],
      }),
    });
    const { ManagerPage } = await import("./ManagerPage");
    renderWithProviders(<ManagerPage />, "/manager");
    expect(await screen.findByText("Sobrecarregado")).toBeTruthy();
    expect(screen.getByText("Equilibrado")).toBeTruthy();
    expect(screen.getByRole("img", { name: "Atrasadas: 3, Hoje: 0, Próximos 7 dias: 1, Depois / sem data: 1" })).toBeTruthy();
    expect(screen.getByText("Tarefas sem dono")).toBeTruthy();

    await userEvent.click(screen.getByRole("button", { name: /Ver tabela/ }));
    expect(screen.getByRole("table")).toBeTruthy();
    expect(screen.getAllByRole("row")).toHaveLength(4);
  });
});
