import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ThemeProvider } from "@/shared/theme/ThemeProvider";
import { mockFetch, renderWithProviders } from "@/test/utils";

const auth = vi.hoisted(() => ({ role: "MEMBER" }));
vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({
    user: { id: "u1", full_name: "Ana Souza", email: "ana@pulse.dev" },
    organization: { id: "o1", name: "Empresa", role: auth.role },
    logout: vi.fn(),
  }),
}));

const me = { enabled: false, available: false, phone: null, verified: false, is_platform_admin: false, individual_allowed: true };

describe("Configurações (admin only)", () => {
  it("sends members to their profile", async () => {
    auth.role = "MEMBER";
    mockFetch({ "GET /api/v1/whatsapp/me": () => me });
    const { SettingsPage } = await import("./SettingsPage");
    renderWithProviders(
      <Routes>
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/profile" element={<p>perfil</p>} />
      </Routes>,
      "/settings",
    );
    expect(await screen.findByText("perfil")).toBeTruthy();
  });

  it("shows the administration to owners/admins", async () => {
    auth.role = "ADMIN";
    mockFetch({ "GET /api/v1/whatsapp/me": () => me });
    const { SettingsPage } = await import("./SettingsPage");
    renderWithProviders(<SettingsPage />, "/settings");
    expect(await screen.findByText("Membros, convites e times")).toBeTruthy();
    expect(await screen.findByText(/ainda não foi ativado/)).toBeTruthy();
  });

  it("profile page has theme, WhatsApp and sign out for everyone", async () => {
    auth.role = "MEMBER";
    mockFetch({ "GET /api/v1/whatsapp/me": () => ({ ...me, enabled: true, available: true, individual_allowed: false }) });
    const { ProfilePage } = await import("./ProfilePage");
    renderWithProviders(
      <ThemeProvider>
        <ProfilePage />
      </ThemeProvider>,
      "/profile",
    );
    expect(await screen.findByText("Ana Souza")).toBeTruthy();
    expect(screen.getByText("Membro", { exact: false })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Sair da conta/ })).toBeTruthy();
    expect(await screen.findByText(/chegam pelo grupo/)).toBeTruthy();
  });
});
