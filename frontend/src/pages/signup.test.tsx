import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AuthProvider } from "@/features/auth/AuthProvider";
import { mockFetch, renderWithProviders } from "@/test/utils";

import { LoginPage } from "./LoginPage";

const unauthenticated = () => ({ __status: 401, code: "UNAUTHORIZED", message: "Authentication required." });

describe("Cadastro público", () => {
  it.each([
    [false, 0],
    [true, 1],
  ])("open=%s shows the 'Criar espaço de trabalho' link %s time(s)", async (open, count) => {
    mockFetch({
      "GET /api/v1/auth/me": unauthenticated,
      "POST /api/v1/auth/refresh": unauthenticated,
      "GET /api/v1/auth/signup": () => ({ open }),
    });
    renderWithProviders(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
      "/login",
    );
    await screen.findByRole("heading", { name: "Bem-vindo de volta" });
    await new Promise((r) => setTimeout(r, 100));
    expect(screen.queryAllByRole("link", { name: "Criar espaço de trabalho" })).toHaveLength(count);
  });
});
