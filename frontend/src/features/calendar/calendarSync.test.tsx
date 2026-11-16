import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

import { CalendarSyncCard, googleSubscribeUrl } from "./CalendarSyncCard";

describe("Agenda no celular", () => {
  it("builds the Google Agenda subscribe link", () => {
    expect(googleSubscribeUrl("https://pulse.app/api/v1/calendar/feed/abc.ics")).toBe(
      "https://calendar.google.com/calendar/r?cid=webcal%3A%2F%2Fpulse.app%2Fapi%2Fv1%2Fcalendar%2Ffeed%2Fabc.ics",
    );
  });

  it("generates the private link and shows it once", async () => {
    mockFetch({
      "POST /api/v1/calendar/link": () => ({ active: true, created_at: "2026-11-16T12:00:00Z", url: "https://pulse.app/api/v1/calendar/feed/abc.ics" }),
      "GET /api/v1/calendar/link": () => ({ active: false, created_at: null, url: null }),
    });
    renderWithProviders(<CalendarSyncCard />);
    await userEvent.click(await screen.findByRole("button", { name: /Conectar minha agenda/ }));
    expect(await screen.findByDisplayValue("https://pulse.app/api/v1/calendar/feed/abc.ics")).toBeTruthy();
    expect(screen.getByRole("link", { name: /Adicionar ao Google Agenda/ }).getAttribute("href")).toContain("calendar.google.com");
    expect(screen.getByRole("button", { name: /Desativar link/ })).toBeTruthy();
  });
});
