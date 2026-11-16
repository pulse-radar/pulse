import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ThemeProvider } from "@/shared/theme/ThemeProvider";
import { mockFetch, renderWithProviders } from "@/test/utils";

vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({ organization: { id: "o1", name: "Empresa", role: "OWNER" }, logout: vi.fn() }),
}));

describe("Busca rápida (Ctrl+K)", () => {
  it("finds tasks, projects and people and opens the task", async () => {
    const calls = mockFetch({
      "GET /api/v1/search": () => ({
        tasks: [{ id: "t1", title: "Reunião com fornecedor", subtitle: "Reforma · Ana", status: "TODO", color: null }],
        projects: [{ id: "p1", title: "Reforma da Loja", subtitle: null, status: null, color: "#F97316" }],
        people: [{ id: "u1", title: "Ana Souza", subtitle: "Comercial", status: null, color: null }],
      }),
    });
    const { CommandPalette } = await import("./CommandPalette");
    renderWithProviders(
      <ThemeProvider>
        <Routes>
          <Route path="/" element={<CommandPalette open onClose={vi.fn()} onOpenCreateTask={vi.fn()} />} />
          <Route path="/tasks" element={<p>tela de tarefas</p>} />
        </Routes>
      </ThemeProvider>,
      "/",
    );
    await userEvent.type(screen.getByLabelText("Buscar"), "reuniao");
    expect(await screen.findByText("Reunião com fornecedor", {}, { timeout: 3000 })).toBeTruthy();
    expect(screen.getByText("Reforma da Loja")).toBeTruthy();
    expect(screen.getByText("Ana Souza")).toBeTruthy();
    expect(calls.some((c) => c.url.includes("/api/v1/search?q=reuniao"))).toBe(true);
    await userEvent.keyboard("{Enter}");
    expect(await screen.findByText("tela de tarefas")).toBeTruthy();
  });
});
