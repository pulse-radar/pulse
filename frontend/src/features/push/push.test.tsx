import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

import { PushCard, urlBase64ToUint8Array } from "./PushCard";

describe("Notificações no aparelho", () => {
  it("decodes the server key for the browser", () => {
    expect(Array.from(urlBase64ToUint8Array("AQID_-8"))).toEqual([1, 2, 3, 255, 239]);
  });

  it("explains when the browser cannot receive notifications", async () => {
    mockFetch({});
    renderWithProviders(<PushCard />);
    expect(await screen.findByText(/Este navegador não aceita notificações/)).toBeTruthy();
  });
});
