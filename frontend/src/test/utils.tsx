import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";

import { ToastProvider } from "@/shared/ui";

export interface MockCall {
  url: string;
  method: string;
  body: unknown;
}

type Handler = (call: MockCall) => unknown;

/** Route-based fetch mock. Unmatched GETs return [] / empty lists so side queries resolve. */
export function mockFetch(handlers: Record<string, Handler>) {
  const calls: MockCall[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();
    let body: unknown = init?.body;
    if (typeof body === "string") {
      try {
        body = JSON.parse(body);
      } catch {
        /* keep raw */
      }
    }
    const call = { url, method, body };
    calls.push(call);
    const key = Object.keys(handlers).find((k) => {
      const [m, path] = k.split(" ");
      return m === method && url.includes(path);
    });
    let payload: unknown;
    if (key) payload = handlers[key](call);
    else if (url.includes("/projects")) payload = { items: [], total: 0, limit: 50, offset: 0 };
    else payload = [];
    const status = (payload as { __status?: number })?.__status ?? 200;
    return new Response(JSON.stringify(payload), {
      status,
      headers: { "content-type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fn);
  return calls;
}

export function renderWithProviders(ui: ReactElement, route = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}
