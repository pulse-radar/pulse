import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { AuthProvider } from "@/features/auth/AuthProvider";
import { MfaCard } from "@/features/auth/MfaCard";
import { mockFetch, renderWithProviders } from "@/test/utils";

import { LoginPage } from "./LoginPage";

const unauthenticated = () => ({ __status: 401, code: "UNAUTHORIZED", message: "Authentication required." });
const session = {
  access_token: "a",
  refresh_token: "r",
  token_type: "bearer",
  expires_in: 900,
  user: { id: "u1", email: "ana@pulse.dev", full_name: "Ana", is_active: true, is_verified: true, created_at: "2026-01-01T00:00:00Z" },
  organization: { id: "o1", name: "Empresa", slug: "empresa", is_personal: false, role: "OWNER" },
};

describe("Verificação em duas etapas", () => {
  it("asks for the code after the password and only then enters", async () => {
    let tries = 0;
    const calls = mockFetch({
      "GET /api/v1/auth/me": unauthenticated,
      "POST /api/v1/auth/refresh": unauthenticated,
      "POST /api/v1/auth/login/verify": () => {
        tries += 1;
        return tries === 1 ? { __status: 401, code: "MFA_WRONG_CODE", message: "Código incorreto. 4 tentativa(s) restante(s)." } : session;
      },
      "POST /api/v1/auth/login/resend": () => ({ mfa_required: true, challenge_id: "c2", channel: "EMAIL", destination: "an•••@pulse.dev" }),
      "POST /api/v1/auth/login": () => ({ __status: 202, mfa_required: true, challenge_id: "c1", channel: "WHATSAPP", destination: "WhatsApp final 4321" }),
    });
    renderWithProviders(
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/dashboard" element={<p>painel</p>} />
        </Routes>
      </AuthProvider>,
      "/login",
    );
    await userEvent.type(await screen.findByLabelText("E-mail"), "ana@pulse.dev");
    await userEvent.type(screen.getByLabelText("Senha"), "StrongPassword123!");
    await userEvent.click(screen.getByRole("button", { name: /Entrar/ }));

    expect(await screen.findByRole("heading", { name: "Digite o código" })).toBeTruthy();
    expect(screen.getByText(/o seu WhatsApp final 4321/)).toBeTruthy();
    const input = screen.getByLabelText("Código de verificação");
    await userEvent.type(input, "12ab3456");
    expect((input as HTMLInputElement).value).toBe("123456");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByText(/Código incorreto/)).toBeTruthy();

    await userEvent.click(screen.getByRole("button", { name: "Reenviar código" }));
    expect(await screen.findByText(/Novo código enviado para an•••@pulse.dev/)).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Código de verificação"), "654321");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByText("painel")).toBeTruthy();
    expect(calls.filter((c) => c.url.endsWith("/login/verify")).at(-1)?.body).toEqual({ challenge_id: "c2", code: "654321" });
  });

  it("profile: enabling requires confirming a code", async () => {
    let enabled = false;
    const calls = mockFetch({
      "POST /api/v1/auth/mfa/setup": () => ({ mfa_required: true, challenge_id: "s1", channel: "EMAIL", destination: "an•••@pulse.dev" }),
      "POST /api/v1/auth/mfa/confirm": () => {
        enabled = true;
        return { enabled: true, channel: "EMAIL", whatsapp_available: false, email_available: true };
      },
      "GET /api/v1/auth/mfa": () => ({ enabled, channel: enabled ? "EMAIL" : null, whatsapp_available: false, email_available: true }),
    });
    renderWithProviders(<MfaCard recommended />);
    expect(await screen.findByText(/Recomendado para administradores/)).toBeTruthy();
    expect(((await screen.findByRole("button", { name: "Ativar com WhatsApp" })) as HTMLButtonElement).disabled).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Ativar com e-mail" }));
    await userEvent.type(await screen.findByLabelText("Código"), "111222");
    await userEvent.click(screen.getByRole("button", { name: /Confirmar e ativar/ }));
    await waitFor(() => expect(screen.getByText("Ativa")).toBeTruthy());
    expect(calls.find((c) => c.url.endsWith("/mfa/confirm"))?.body).toEqual({ challenge_id: "s1", code: "111222" });
  });
});
