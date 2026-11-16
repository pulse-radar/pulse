import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

import { TemplateProjectForm } from "./ProjectTemplates";

const loja = {
  id: "builtin:abertura-loja",
  name: "Abertura de loja",
  description: "Do contrato à inauguração.",
  color: "#F97316",
  builtin: true,
  duration_days: 21,
  items: [
    { title: "Assinar contrato de locação", offset_days: 0, priority: "HIGH", checklist: ["Vistoria", "Assinar"] },
    { title: "Inauguração", offset_days: 21, priority: "URGENT", checklist: [] },
  ],
};

describe("TemplateProjectForm", () => {
  it("previews the tasks and creates the project from the template", async () => {
    const calls = mockFetch({
      "GET /api/v1/project-templates": () => [loja],
      "POST /api/v1/project-templates/instantiate": () => ({ project_id: "p9" }),
    });
    renderWithProviders(
      <Routes>
        <Route path="/projects" element={<TemplateProjectForm onCancel={vi.fn()} />} />
        <Route path="/projects/:id" element={<p>projeto criado</p>} />
      </Routes>,
      "/projects",
    );
    await userEvent.click(await screen.findByRole("radio", { name: /Abertura de loja/ }));
    expect(screen.getByLabelText("Nome do projeto")).toHaveProperty("value", "Abertura de loja");
    expect(screen.getByRole("list", { name: "Tarefas do modelo" }).textContent).toMatch(/Assinar contrato de locação.*Inauguração/);
    expect(screen.getByText("2 itens")).toBeTruthy();

    await userEvent.clear(screen.getByLabelText("Nome do projeto"));
    await userEvent.type(screen.getByLabelText("Nome do projeto"), "Loja Centro");
    const date = screen.getByLabelText("Data de início");
    await userEvent.clear(date);
    await userEvent.type(date, "2026-12-01");
    await userEvent.click(screen.getByRole("button", { name: /Criar projeto com 2 tarefas/ }));
    await waitFor(() => expect(screen.getByText("projeto criado")).toBeTruthy());
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      template_id: "builtin:abertura-loja",
      name: "Loja Centro",
      start_date: "2026-12-01",
      assignee_id: null,
    });
  });
});
