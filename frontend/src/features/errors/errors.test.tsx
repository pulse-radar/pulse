import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

import { ErrorBoundary } from "./ErrorBoundary";
import { ErrorsCard } from "./ErrorsCard";
import { reportError, resetReporter } from "./reporter";

function Broken(): JSX.Element {
  throw new Error("Cannot read properties of undefined (reading 'title')");
}

describe("Registro de erros", () => {
  beforeEach(() => resetReporter());

  it("reports once per page load and ignores extension noise", async () => {
    const calls = mockFetch({ "POST /api/v1/errors": () => ({ __status: 204 }) });
    reportError(new TypeError("x is undefined"));
    reportError(new TypeError("x is undefined"));
    reportError("Unchecked runtime.lastError: Could not establish connection");
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].body).toMatchObject({ message: "TypeError: x is undefined", url: "/" });
  });

  it("shows a friendly screen instead of a blank page and reports the crash", async () => {
    const calls = mockFetch({ "POST /api/v1/errors": () => ({ __status: 204 }) });
    const spy = vi.spyOn(console, "error").mockImplementation(() => undefined);
    render(
      <ErrorBoundary>
        <Broken />
      </ErrorBoundary>,
    );
    expect(screen.getByRole("alert").textContent).toContain("Algo deu errado nesta tela");
    expect(screen.getByRole("button", { name: "Recarregar" })).toBeTruthy();
    await waitFor(() => expect(calls).toHaveLength(1));
    expect((calls[0].body as { stack: string }).stack).toContain("Componentes:");
    spy.mockRestore();
  });

  it("lists open errors for admins and resolves them", async () => {
    let open = true;
    const calls = mockFetch({
      "POST /api/v1/errors/e1/resolve": () => {
        open = false;
        return { id: "e1" };
      },
      "GET /api/v1/errors": () =>
        open
          ? [
              {
                id: "e1",
                source: "backend",
                message: "RuntimeError: banco caiu",
                stack: "Traceback...",
                url: "GET /api/v1/tasks",
                user_agent: null,
                release: "4146012",
                count: 3,
                created_at: "2026-11-16T12:00:00Z",
                last_seen_at: "2026-11-16T13:00:00Z",
                resolved_at: null,
              },
            ]
          : [],
    });
    renderWithProviders(<ErrorsCard />);
    expect(await screen.findByText("RuntimeError: banco caiu")).toBeTruthy();
    expect(screen.getByText(/3× · última vez .* · GET \/api\/v1\/tasks · versão 4146012/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Detalhes técnicos" }));
    expect(screen.getByText("Traceback...")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: /Resolvido/ }));
    expect(await screen.findByText("Nenhum erro em aberto.")).toBeTruthy();
    expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/errors/e1/resolve"))).toBe(true);
  });
});
