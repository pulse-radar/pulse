import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

const auth = vi.hoisted(() => ({ role: "ADMIN" }));
vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({ user: { id: "u1", full_name: "Ana" }, organization: { id: "o1", name: "Empresa", role: auth.role } }),
}));

const entry = (id: string, action: string, label: string, when: string) => ({
  id,
  action,
  created_at: when,
  entity_type: "TASK",
  entity_id: `e${id}`,
  entity_label: label,
  actor_id: "u1",
  actor_name: "Ana Souza",
});

describe("Auditoria", () => {
  it("lists what happened in readable Portuguese and filters by type", async () => {
    auth.role = "ADMIN";
    const calls = mockFetch({
      "GET /api/v1/audit": () => ({
        total: 2,
        items: [
          entry("1", "TASK_DELETED", "Comprar cimento", "2026-11-16T14:05:00Z"),
          entry("2", "ATTACHMENT_CREATED", "Vistoria", "2026-11-15T12:00:00Z"),
        ],
      }),
    });
    const { AuditPage } = await import("./AuditPage");
    renderWithProviders(<AuditPage />);
    const list = await screen.findByRole("list", { name: "Histórico de auditoria" });
    await waitFor(() => expect(list.textContent).toContain("Ana Souza removeu a tarefa “Comprar cimento”"));
    expect(list.textContent).toContain("anexou um arquivo “Vistoria”");
    expect(screen.getByText("2 registros")).toBeTruthy();

    await userEvent.selectOptions(screen.getByLabelText("Tipo"), "files");
    await waitFor(() => expect(calls.some((c) => c.url.includes("category=files"))).toBe(true));
    expect(screen.getByRole("link", { name: /Baixar planilha/ }).getAttribute("href")).toContain("/api/v1/audit/export.csv?category=files");
  });

  it("sends members away", async () => {
    auth.role = "MEMBER";
    mockFetch({});
    const { AuditPage } = await import("./AuditPage");
    renderWithProviders(
      <Routes>
        <Route path="/audit" element={<AuditPage />} />
        <Route path="/dashboard" element={<p>painel</p>} />
      </Routes>,
      "/audit",
    );
    expect(await screen.findByText("painel")).toBeTruthy();
  });
});
