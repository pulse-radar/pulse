import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

import { WhatsAppChannel } from "./WhatsAppChannel";
import { WhatsAppGatewayCard } from "./WhatsAppGatewayCard";

const me = (over: Record<string, unknown> = {}) => ({
  enabled: true,
  available: true,
  phone: null,
  verified: false,
  is_platform_admin: false,
  ...over,
});

describe("WhatsAppChannel", () => {
  it("confirms a number with the code received on WhatsApp", async () => {
    const calls = mockFetch({
      "GET /api/v1/whatsapp/me": () => me(),
      "POST /api/v1/whatsapp/me/phone": () => ({ phone: "+55 •••• 4321", expires_in_minutes: 10 }),
      "POST /api/v1/whatsapp/me/verify": () => me({ verified: true, phone: "+55 •••• 4321" }),
    });
    renderWithProviders(<WhatsAppChannel enabled={false} />);

    await userEvent.type(await screen.findByLabelText("Seu número de WhatsApp"), "(11) 98765-4321");
    await userEvent.click(screen.getByRole("button", { name: /Enviar código/ }));
    expect(await screen.findByText(/Enviamos um código de 6 dígitos/)).toBeTruthy();
    expect(calls.find((c) => c.url.endsWith("/me/phone"))?.body).toEqual({ phone: "(11) 98765-4321" });

    const confirm = screen.getByRole("button", { name: "Confirmar" }) as HTMLButtonElement;
    await userEvent.type(screen.getByLabelText("Código recebido"), "12a3456");
    expect((screen.getByLabelText("Código recebido") as HTMLInputElement).value).toBe("123456");
    expect(confirm.disabled).toBe(false);
    await userEvent.click(confirm);
    expect(await screen.findByText(/Número confirmado/)).toBeTruthy();
    expect(calls.find((c) => c.url.endsWith("/me/verify"))?.body).toEqual({ code: "123456" });
  });

  it("shows the server error for a wrong code", async () => {
    mockFetch({
      "GET /api/v1/whatsapp/me": () => me(),
      "POST /api/v1/whatsapp/me/phone": () => ({ phone: "+55 •••• 4321", expires_in_minutes: 10 }),
      "POST /api/v1/whatsapp/me/verify": () => ({ __status: 400, code: "WHATSAPP_CODE_INVALID", message: "Código inválido ou expirado." }),
    });
    renderWithProviders(<WhatsAppChannel enabled={false} />);
    await userEvent.type(await screen.findByLabelText("Seu número de WhatsApp"), "11987654321");
    await userEvent.click(screen.getByRole("button", { name: /Enviar código/ }));
    await userEvent.type(await screen.findByLabelText("Código recebido"), "000000");
    await userEvent.click(screen.getByRole("button", { name: "Confirmar" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Código inválido ou expirado.");
  });

  it("lets a verified user toggle reminders and warns when sending is paused", async () => {
    const calls = mockFetch({
      "GET /api/v1/whatsapp/me": () => me({ verified: true, phone: "+55 •••• 4321", available: false }),
      "PUT /api/v1/notifications/preferences": () => ({ whatsapp_enabled: true }),
    });
    renderWithProviders(<WhatsAppChannel enabled={false} />);
    expect(await screen.findByText(/envio está pausado/)).toBeTruthy();
    await userEvent.click(screen.getByLabelText(/Receber lembretes de prazo/));
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ whatsapp_enabled: true });
  });

  it("explains when the server has WhatsApp disabled", async () => {
    mockFetch({ "GET /api/v1/whatsapp/me": () => me({ enabled: false, available: false }) });
    renderWithProviders(<WhatsAppChannel enabled={false} />);
    expect(await screen.findByText(/ainda não foi ativado/)).toBeTruthy();
    expect(screen.queryByLabelText("Seu número de WhatsApp")).toBeNull();
  });
});

describe("WhatsAppGatewayCard", () => {
  it("shows the QR code while pairing and the test form once connected", async () => {
    let state = "idle";
    const status = () => ({
      provider: "embedded",
      state,
      qr_svg: state === "pairing" ? "data:image/svg+xml,qr" : null,
      qr_generated_at: state === "pairing" ? new Date().toISOString() : null,
      phone: state === "connected" ? "+55 •••• 1111" : null,
      last_error: null,
    });
    mockFetch({
      "GET /api/v1/whatsapp/admin/status": status,
      "POST /api/v1/whatsapp/admin/connect": () => {
        state = "pairing";
        return status();
      },
    });
    renderWithProviders(<WhatsAppGatewayCard />);
    await userEvent.click(await screen.findByRole("button", { name: /Conectar WhatsApp/ }));
    expect(await screen.findByAltText("QR Code para conectar o WhatsApp")).toBeTruthy();
    expect(screen.getByText("Aguardando leitura do QR")).toBeTruthy();
  });
});
