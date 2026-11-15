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

describe("ForgotPasswordPage", () => {
  it("always shows the same neutral confirmation", async () => {
    const { ForgotPasswordPage } = await import("./ForgotPasswordPage");
    const calls = mockFetch({
      "POST /api/v1/auth/password/forgot": () => ({ status: "ok", message: "ok" }),
    });
    renderWithProviders(<ForgotPasswordPage />, "/forgot-password");
    await userEvent.type(screen.getByLabelText("E-mail da conta"), "ana@pulse.dev");
    await userEvent.click(screen.getByRole("button", { name: /Enviar link/ }));
    expect(await screen.findByRole("heading", { name: "Confira seu e-mail" })).toBeTruthy();
    expect(screen.getByRole("status").textContent).toMatch(/Se existir uma conta para ana@pulse.dev/);
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ email: "ana@pulse.dev" });
  });
});

describe("ResetPasswordPage", () => {
  it("rejects a missing token without calling the API", async () => {
    const { ResetPasswordPage } = await import("./ResetPasswordPage");
    const calls = mockFetch({});
    renderWithProviders(<ResetPasswordPage />, "/reset-password");
    expect(await screen.findByRole("heading", { name: "Link inválido ou expirado" })).toBeTruthy();
    expect(calls.length).toBe(0);
  });

  it("validates the token, checks confirmation and saves the new password", async () => {
    const { ResetPasswordPage } = await import("./ResetPasswordPage");
    const calls = mockFetch({
      "GET /api/v1/auth/password/reset/validate": () => ({ valid: true }),
      "POST /api/v1/auth/password/reset": () => ({ status: "password_reset", message: "ok" }),
    });
    renderWithProviders(<ResetPasswordPage />, "/reset-password?token=abc123token");
    expect(await screen.findByRole("heading", { name: "Crie uma nova senha" })).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Nova senha"), "NovaSenha123!");
    await userEvent.type(screen.getByLabelText("Confirmar nova senha"), "Diferente123!");
    await userEvent.click(screen.getByRole("button", { name: /Salvar nova senha/ }));
    expect(await screen.findByText("As senhas não coincidem.")).toBeTruthy();
    expect(calls.some((c) => c.method === "POST")).toBe(false);

    await userEvent.clear(screen.getByLabelText("Confirmar nova senha"));
    await userEvent.type(screen.getByLabelText("Confirmar nova senha"), "NovaSenha123!");
    await userEvent.click(screen.getByRole("button", { name: /Salvar nova senha/ }));
    expect(await screen.findByRole("heading", { name: "Senha redefinida" })).toBeTruthy();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ token: "abc123token", new_password: "NovaSenha123!" });
  });

  it("shows the invalid state when the server rejects an expired link", async () => {
    const { ResetPasswordPage } = await import("./ResetPasswordPage");
    mockFetch({ "GET /api/v1/auth/password/reset/validate": () => ({ valid: false }) });
    renderWithProviders(<ResetPasswordPage />, "/reset-password?token=expired");
    expect(await screen.findByRole("heading", { name: "Link inválido ou expirado" })).toBeTruthy();
    expect(screen.getByRole("link", { name: /Solicitar novo link/ }).getAttribute("href")).toBe("/forgot-password");
  });
});

describe("LoginPage forgot link", () => {
  it("links to password recovery", async () => {
    mockFetch({ "GET /api/v1/auth/me": unauthenticated, "POST /api/v1/auth/refresh": unauthenticated });
    renderWithProviders(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
      "/login",
    );
    const link = await screen.findByRole("link", { name: "Esqueceu a senha?" });
    expect(link.getAttribute("href")).toBe("/forgot-password");
  });
});
