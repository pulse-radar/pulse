import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { TaskItem } from "@/features/tasks/types";
import { mockFetch, renderWithProviders } from "@/test/utils";

import { ApprovalBanner } from "./ApprovalBanner";
import { wentToApproval } from "./api";
import { PendingApprovalsCard } from "./PendingApprovalsCard";

const pending = {
  id: "t1",
  title: "Pagar fornecedor X",
  status: "IN_REVIEW",
  approval_status: "PENDING",
  approval_requested_at: "2026-11-16T15:00:00Z",
  assignee: { id: "u2", full_name: "Bruno Membro", email: "b@x" },
} as unknown as TaskItem;

describe("Aprovação do gestor", () => {
  it("detects a completion that became an approval request", () => {
    expect(wentToApproval({ approval_status: null }, { approval_status: "PENDING", status: "IN_REVIEW" })).toBe(true);
    expect(wentToApproval({ approval_status: "PENDING" }, { approval_status: "PENDING", status: "IN_REVIEW" })).toBe(false);
    expect(wentToApproval({ approval_status: null }, { approval_status: "APPROVED", status: "DONE" })).toBe(false);
  });

  it("members only see the waiting state", () => {
    mockFetch({});
    renderWithProviders(<ApprovalBanner task={pending} isManager={false} requesterName="Bruno" />);
    expect(screen.getByText("Aguardando aprovação do gestor")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Aprovar/ })).toBeNull();
  });

  it("manager sends back with a note, or approves from the manager dashboard", async () => {
    let list = [pending];
    const calls = mockFetch({
      "GET /api/v1/approvals/pending": () => list,
      "POST /api/v1/approvals/t1": (c) => {
        list = [];
        const body = c.body as { approve: boolean };
        return { ...pending, status: body.approve ? "DONE" : "IN_PROGRESS", approval_status: body.approve ? "APPROVED" : "REJECTED" };
      },
    });
    renderWithProviders(<PendingApprovalsCard />);
    expect(await screen.findByText("Pagar fornecedor X")).toBeTruthy();
    expect(screen.getByText("· Bruno Membro")).toBeTruthy();

    await userEvent.click(screen.getByRole("button", { name: /Devolver/ }));
    await userEvent.type(screen.getByLabelText("O que precisa ajustar?"), "Falta o comprovante");
    await userEvent.click(screen.getByRole("button", { name: "Devolver para ajustes" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ approve: false, note: "Falta o comprovante" }));
    expect(await screen.findByText(/Nada esperando por você/)).toBeTruthy();
  });

  it("shows the manager's note when it was sent back", () => {
    mockFetch({});
    renderWithProviders(
      <ApprovalBanner task={{ ...pending, status: "IN_PROGRESS", approval_status: "REJECTED", approval_note: "Falta o comprovante" } as TaskItem} isManager={false} />,
    );
    expect(screen.getByText("Devolvida pelo gestor")).toBeTruthy();
    expect(screen.getByText("Falta o comprovante")).toBeTruthy();
  });
});
