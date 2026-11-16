import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

import { AttachmentsPanel, formatBytes } from "./AttachmentsPanel";

const pdf = {
  id: "a1",
  file_name: "Orçamento obra.pdf",
  content_type: "application/pdf",
  extension: ".pdf",
  size_bytes: 245_000,
  is_image: false,
  uploaded_by_name: "Ana Souza",
  created_at: "2026-11-16T12:00:00Z",
  can_delete: true,
};

function fakeXhr(status: number, body: unknown) {
  const sent: FormData[] = [];
  class FakeXHR {
    upload: { onprogress: ((e: ProgressEvent) => void) | null } = { onprogress: null };
    status = status;
    responseText = JSON.stringify(body);
    withCredentials = false;
    onload: (() => void) | null = null;
    onerror: (() => void) | null = null;
    onabort: (() => void) | null = null;
    open() {}
    abort() {
      this.onabort?.();
    }
    send(form: FormData) {
      sent.push(form);
      this.upload.onprogress?.({ lengthComputable: true, loaded: 40, total: 100 } as ProgressEvent);
      setTimeout(() => this.onload?.(), 0);
    }
  }
  vi.stubGlobal("XMLHttpRequest", FakeXHR);
  return sent;
}

describe("AttachmentsPanel", () => {
  it("lists files and removes one after confirmation", async () => {
    const calls = mockFetch({
      "GET /api/v1/tasks/t1/attachments": () => [pdf],
      "DELETE /api/v1/attachments/a1": () => ({ __status: 204 }),
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    renderWithProviders(<AttachmentsPanel owner={{ kind: "task", id: "t1" }} canWrite />);
    expect(await screen.findByText("Orçamento obra.pdf")).toBeTruthy();
    expect(screen.getByText(/239 KB · Ana Souza/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Baixar Orçamento obra.pdf" }).getAttribute("href")).toContain("/api/v1/attachments/a1/download");
    await userEvent.click(screen.getByRole("button", { name: "Remover Orçamento obra.pdf" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
  });

  it("uploads with progress and offers retry when the server refuses", async () => {
    mockFetch({ "GET /api/v1/tasks/t1/attachments": () => [] });
    const sent = fakeXhr(422, { code: "FILE_TYPE_MISMATCH", message: "O conteúdo do arquivo não corresponde à extensão informada." });
    renderWithProviders(<AttachmentsPanel owner={{ kind: "task", id: "t1" }} canWrite />);
    expect(await screen.findByText(/Nenhum anexo ainda/)).toBeTruthy();
    fireEvent.change(screen.getByTestId("attachment-input"), { target: { files: [new File(["x"], "foto.png", { type: "image/png" })] } });
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", expect.stringMatching(/não corresponde/));
    expect((sent[0].get("file") as File).name).toBe("foto.png");
    expect(screen.getByRole("button", { name: /Tentar de novo/ })).toBeTruthy();
  });

  it("blocks files over 10 MB before sending and is read-only for viewers", async () => {
    mockFetch({ "GET /api/v1/projects/p1/attachments": () => [] });
    const sent = fakeXhr(201, pdf);
    const { unmount } = renderWithProviders(<AttachmentsPanel owner={{ kind: "project", id: "p1" }} canWrite />);
    const big = new File([new Uint8Array(11 * 1024 * 1024)], "video.pdf", { type: "application/pdf" });
    fireEvent.change(await screen.findByTestId("attachment-input"), { target: { files: [big] } });
    expect(await screen.findByText(/Passa do limite de 10 MB/)).toBeTruthy();
    expect(sent).toHaveLength(0);
    unmount();
    renderWithProviders(<AttachmentsPanel owner={{ kind: "project", id: "p1" }} canWrite={false} />);
    expect(await screen.findByText("Nenhum anexo ainda.")).toBeTruthy();
    expect(screen.queryByTestId("attachment-input")).toBeNull();
  });

  it("formats sizes in Portuguese", () => {
    expect(formatBytes(900)).toBe("900 B");
    expect(formatBytes(2_621_440)).toBe("2,5 MB");
  });
});
