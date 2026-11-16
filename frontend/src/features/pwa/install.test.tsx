import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "@/test/utils";

import { InstallAppCard } from "./InstallApp";

describe("InstallAppCard", () => {
  it("offers the browser install prompt when available", async () => {
    renderWithProviders(<InstallAppCard />);
    const prompt = vi.fn().mockResolvedValue(undefined);
    const event = Object.assign(new Event("beforeinstallprompt"), {
      prompt,
      userChoice: Promise.resolve({ outcome: "accepted" as const }),
    });
    act(() => {
      window.dispatchEvent(event);
    });
    await userEvent.click(await screen.findByRole("button", { name: /Instalar o app/ }));
    expect(prompt).toHaveBeenCalled();
  });

  it("explains how to install on iPhone", () => {
    const ua = vi.spyOn(navigator, "userAgent", "get").mockReturnValue("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)");
    renderWithProviders(<InstallAppCard />);
    expect(screen.getByText("Adicionar à Tela de Início")).toBeTruthy();
    ua.mockRestore();
  });
});
