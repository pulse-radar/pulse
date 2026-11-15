import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { AuthProvider } from "@/features/auth/AuthProvider";
import { mockFetch, renderWithProviders } from "@/test/utils";

import { LoginPage } from "./LoginPage";
import { passwordStrength, RegisterPage } from "./RegisterPage";

const unauthenticated = () => ({ __status: 401, code: "UNAUTHORIZED", message: "Authentication required." });

describe("passwordStrength", () => {
  it("scores length, case mix and symbols", () => {
    expect(passwordStrength("")).toBe(0);
    expect(passwordStrength("abcdefgh")).toBe(1);
    expect(passwordStrength("Abcdefgh")).toBe(2);
    expect(passwordStrength("Abcdefgh1!xyz")).toBe(4);
  });
});

describe("LoginPage", () => {
  it("renders the branded form and shows a friendly error on wrong credentials", async () => {
    const calls = mockFetch({
      "GET /api/v1/auth/me": unauthenticated,
      "POST /api/v1/auth/refresh": unauthenticated,
      "POST /api/v1/auth/login": () => ({ __status: 401, code: "INVALID_CREDENTIALS", message: "Invalid credentials" }),
    });
    renderWithProviders(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
      "/login",
    );
    expect(await screen.findByRole("heading", { name: "Bem-vindo de volta" })).toBeTruthy();
    await userEvent.type(screen.getByLabelText("E-mail"), "ana@pulse.dev");
    await userEvent.type(screen.getByLabelText("Senha"), "senha-errada");
    await userEvent.click(screen.getByRole("button", { name: /Entrar/ }));
    expect(await screen.findByText("E-mail ou senha incorretos.")).toBeTruthy();
    expect(calls.find((c) => c.url.endsWith("/auth/login"))?.body).toMatchObject({ email: "ana@pulse.dev", remember_me: true });
  });

  it("validates fields before calling the API and toggles password visibility", async () => {
    const calls = mockFetch({ "GET /api/v1/auth/me": unauthenticated, "POST /api/v1/auth/refresh": unauthenticated });
    renderWithProviders(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
      "/login",
    );
    await screen.findByRole("heading", { name: "Bem-vindo de volta" });
    await userEvent.click(screen.getByRole("button", { name: /Entrar/ }));
    await waitFor(() => expect(screen.getAllByRole("alert").length).toBeGreaterThan(0));
    expect(calls.some((c) => c.url.endsWith("/auth/login"))).toBe(false);

    const password = screen.getByLabelText("Senha") as HTMLInputElement;
    expect(password.type).toBe("password");
    await userEvent.click(screen.getByRole("button", { name: "Exibir senha" }));
    expect(password.type).toBe("text");
  });
});

describe("RegisterPage", () => {
  it("shows password strength feedback as the user types", async () => {
    mockFetch({ "GET /api/v1/auth/me": unauthenticated, "POST /api/v1/auth/refresh": unauthenticated });
    renderWithProviders(
      <AuthProvider>
        <RegisterPage />
      </AuthProvider>,
      "/register",
    );
    await screen.findByRole("heading", { name: "Crie seu espaço" });
    await userEvent.type(screen.getByLabelText("Senha"), "Abcdefgh1!xyz");
    expect(await screen.findByText("Forte")).toBeTruthy();
  });
});
