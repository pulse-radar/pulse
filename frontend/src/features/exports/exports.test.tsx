import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

import { ExportButtons, exportQuery } from "./ExportMenu";

vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({ user: { id: "u1" }, organization: { id: "o1", name: "Empresa X", role: "MEMBER" } }),
}));

describe("Exportar", () => {
  it("keeps only the filters in use", () => {
    expect(exportQuery({ status: "", project_id: "p1", assigned_to_me: false, search: undefined, deadline_state: "OVERDUE" })).toBe(
      "project_id=p1&deadline_state=OVERDUE",
    );
  });

  it("links Excel to the API and PDF to the print report", () => {
    renderWithProviders(<ExportButtons filters={{ project_id: "p1", title: "Projeto Loja" }} />);
    expect(screen.getByRole("link", { name: /Excel/ }).getAttribute("href")).toMatch(/\/api\/v1\/exports\/tasks\.xlsx\?project_id=p1$/);
    expect(screen.getByRole("link", { name: /PDF/ }).getAttribute("href")).toBe("/print/tasks?project_id=p1&title=Projeto+Loja");
  });

  it("print report groups tasks by status and highlights late ones", async () => {
    const print = vi.spyOn(window, "print").mockImplementation(() => undefined);
    mockFetch({
      "GET /api/v1/tasks": () => ({
        total: 2,
        limit: 200,
        offset: 0,
        items: [
          { id: "1", title: "Pagar aluguel", status: "TODO", priority: "HIGH", due_at: "2026-11-10T15:00:00Z", due_has_time: true, deadline_state: "OVERDUE", assignee: { full_name: "Ana" }, project: null, progress_percent: 50 },
          { id: "2", title: "Entregar relatório", status: "DONE", priority: "LOW", due_at: null, due_has_time: false, deadline_state: "COMPLETED", assignee: null, project: { name: "Loja" }, progress_percent: null },
        ],
      }),
    });
    const { PrintTasksPage } = await import("@/pages/PrintTasksPage");
    renderWithProviders(<PrintTasksPage />, "/print/tasks?title=Projeto+Loja");
    expect(await screen.findByText("Pagar aluguel")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Projeto Loja");
    expect(screen.getByText(/2 tarefa\(s\) · 1 atrasada\(s\) · 1 concluída\(s\)/)).toBeTruthy();
    expect(screen.getByText("A fazer (1)")).toBeTruthy();
    expect(screen.getByText("Concluída (1)")).toBeTruthy();
    await new Promise((r) => setTimeout(r, 700));
    expect(print).toHaveBeenCalled();
    print.mockRestore();
  });
});
