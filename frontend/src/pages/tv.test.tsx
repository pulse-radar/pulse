import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({ user: { id: "u1", full_name: "Ana" }, organization: { id: "o1", name: "Empresa", role: "OWNER" } }),
}));

const task = (id: string, title: string, deadline_state: string) => ({
  id,
  title,
  status: "TODO",
  priority: "URGENT",
  due_at: new Date().toISOString(),
  due_has_time: true,
  deadline_state,
  overdue_seconds: 172800,
  risk_level: "HIGH",
  risk_score: 90,
  project: { id: "p1", name: "Loja Centro", color: "#F97316" },
  assignee: { id: "u1", full_name: "Ana Souza", email: "a@p.dev" },
});

describe("Modo TV", () => {
  it("shows the counters and today's work, and Esc goes back", { timeout: 20000 }, async () => {
    mockFetch({
      "GET /api/v1/calendar/digest": () => ({
        period: "daily",
        timezone: "America/Sao_Paulo",
        generated_at: new Date().toISOString(),
        overdue: [task("t1", "Renovar contrato", "OVERDUE")],
        due_today: [task("t2", "Reunião às 14h", "TODAY")],
        upcoming: [],
        critical_risk: [],
        projects_at_risk: [],
      }),
    });
    const { TvModePage } = await import("./TvModePage");
    renderWithProviders(
      <Routes>
        <Route path="/tv" element={<TvModePage />} />
        <Route path="/dashboard" element={<p>dashboard</p>} />
      </Routes>,
      "/tv",
    );
    expect(await screen.findByRole("heading", { name: /Atrasadas/ }, { timeout: 5000 })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Renovar contrato" })).toBeTruthy();
    expect(screen.getByText("2 dias de atraso")).toBeTruthy();
    expect(screen.getAllByText("Reunião às 14h").length).toBeGreaterThan(0); // ticker
    await userEvent.keyboard("{ArrowRight}");
    expect(await screen.findByRole("heading", { name: /Vencem hoje/ }, { timeout: 5000 })).toBeTruthy();
    await userEvent.keyboard("{Escape}");
    expect(await screen.findByText("dashboard", {}, { timeout: 5000 })).toBeTruthy();
  });
});
