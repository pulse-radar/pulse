import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

import { AutoCaptureCard, settingsDiff } from "./AutoCaptureCard";
import type { CaptureStatus } from "./api";

const base: CaptureStatus = {
  google_available: true,
  realtime_drive_calendar: true,
  realtime_gmail: false,
  connected: false,
  google_email: null,
  google_status: "DISCONNECTED",
  google_error: null,
  mode: "AUTO",
  default_project_id: null,
  gmail_enabled: false,
  gmail_label: "PULSE",
  drive_enabled: false,
  drive_folder_id: null,
  drive_folder_name: null,
  meet_notes_enabled: false,
  calendar_enabled: false,
  calendar_id: "primary",
  calendar_keyword: null,
  cronograma_enabled: false,
  cronograma_file_id: null,
  cronograma_file_name: null,
  cronograma_horizon_days: 0,
  cronograma_owner: null,
  meeting_webhook_active: false,
  meeting_webhook_created_at: null,
  meeting_webhook_url: null,
  last_sync_at: null,
  recent: [],
};

const connected: CaptureStatus = { ...base, connected: true, google_status: "ACTIVE", google_email: "ana@gmail.com" };

describe("Captura automática", () => {
  it("sends only what changed", () => {
    const before = {
      mode: "AUTO" as const, default_project_id: "", gmail_enabled: false, gmail_label: "PULSE", drive_enabled: false,
      drive_folder: "", meet_notes_enabled: false, calendar_enabled: false, calendar_id: "primary", calendar_keyword: "",
      cronograma_enabled: false, cronograma_file: "", cronograma_horizon_days: 7,
    };
    expect(settingsDiff(before, { ...before, gmail_enabled: true, gmail_label: " Tarefas " })).toEqual({
      gmail_enabled: true,
      gmail_label: "Tarefas",
    });
    expect(settingsDiff({ ...before, default_project_id: "p1" }, before)).toEqual({ clear_default_project: true });
  });

  it("starts the Google connection", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    mockFetch({
      "GET /api/v1/capture": () => base,
      "POST /api/v1/capture/google/connect": () => ({ url: "https://accounts.google.com/o/oauth2/v2/auth?x=1" }),
    });
    renderWithProviders(<AutoCaptureCard />);
    await userEvent.click(await screen.findByRole("button", { name: /Conectar conta Google/ }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://accounts.google.com/o/oauth2/v2/auth?x=1"));
    vi.unstubAllGlobals();
  });

  it("turns on Gmail and saves", async () => {
    const calls = mockFetch({
      "GET /api/v1/capture": () => connected,
      "PUT /api/v1/capture/settings": () => ({ ...connected, gmail_enabled: true }),
    });
    renderWithProviders(<AutoCaptureCard />);
    expect(await screen.findByText("ana@gmail.com")).toBeTruthy();
    await userEvent.click(screen.getByRole("checkbox", { name: /Gmail/ }));
    expect(screen.getByText("A cada minuto")).toBeTruthy(); // no Pub/Sub topic on this server
    await userEvent.click(screen.getByRole("button", { name: /Salvar captura/ }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ gmail_enabled: true });
  });

  it("turns on the IDECAN/IDIB schedules with the Drive file", async () => {
    const calls = mockFetch({
      "GET /api/v1/capture": () => connected,
      "PUT /api/v1/capture/settings": () => ({ ...connected, cronograma_enabled: true }),
    });
    renderWithProviders(<AutoCaptureCard />);
    await userEvent.click(await screen.findByRole("checkbox", { name: /Cronogramas IDECAN\/IDIB/ }));
    await userEvent.type(screen.getByLabelText(/Link do cronogramas.json/), "https://drive.google.com/file/d/abc123456789/view");
    await userEvent.click(screen.getByRole("button", { name: /Salvar captura/ }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({
      cronograma_enabled: true,
      cronograma_file: "https://drive.google.com/file/d/abc123456789/view",
    });
    expect((screen.getByLabelText("Quando criar as tarefas") as HTMLSelectElement).value).toBe("0");
  });

  it("explains when a colleague already keeps the schedules on", async () => {
    mockFetch({ "GET /api/v1/capture": () => ({ ...connected, cronograma_owner: "Bruno Colega" }) });
    renderWithProviders(<AutoCaptureCard />);
    expect(await screen.findByText(/Já capturados por Bruno Colega/)).toBeTruthy();
  });

  it("shows the meeting webhook once and recent captures", async () => {
    mockFetch({
      "GET /api/v1/capture": () => ({
        ...connected,
        recent: [
          { source: "GMAIL", title: "Enviar orçamento", link: null, status: "CREATED", tasks_created: 1, task_id: "t1",
            import_job_id: "j1", created_at: "2026-12-16T12:00:00Z", updated_at: "2026-12-16T12:00:00Z" },
          { source: "MEETING", title: "Kickoff", link: null, status: "REVIEW", tasks_created: 0, task_id: null,
            import_job_id: "j2", created_at: "2026-12-16T12:01:00Z", updated_at: "2026-12-16T12:01:00Z" },
        ],
      }),
      "POST /api/v1/capture/meetings/link": () => ({
        ...connected, meeting_webhook_active: true, meeting_webhook_created_at: "2026-12-16T12:00:00Z",
        meeting_webhook_url: "https://api.pulse.test/webhooks/meetings/abc",
      }),
    });
    renderWithProviders(<AutoCaptureCard />);
    expect(await screen.findByText("Tarefa criada")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Revisar" }).getAttribute("href")).toBe("/import/j2");
    await userEvent.click(screen.getByRole("button", { name: /Gerar link de reuniões/ }));
    expect(await screen.findByDisplayValue("https://api.pulse.test/webhooks/meetings/abc")).toBeTruthy();
  });
});
