import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { OrganizationMember } from "@/features/tasks/types";
import { mockFetch, renderWithProviders } from "@/test/utils";

import { MemberEditModal } from "./MemberEditModal";

const carla: OrganizationMember = {
  user_id: "u2",
  full_name: "Carla Souza",
  email: "carla@pulse.dev",
  role: "MEMBER",
  avatar_url: null,
  phone: null,
  department: null,
  whatsapp: null,
  whatsapp_status: "none",
};

describe("MemberEditModal", () => {
  it("admin registers the member's WhatsApp, sector and phone", async () => {
    const calls = mockFetch({
      "PATCH /api/v1/organizations/members/u2/profile": () => ({
        member: { ...carla, whatsapp_status: "pending" },
        invite_sent: true,
      }),
    });
    const onClose = vi.fn();
    renderWithProviders(<MemberEditModal member={carla} isSelf={false} isAdmin onClose={onClose} />);
    await userEvent.type(screen.getByLabelText("Setor"), "Comercial");
    await userEvent.type(screen.getByLabelText("Telefone"), "(11) 3456-7890");
    await userEvent.type(screen.getByLabelText("Número do WhatsApp"), "(11) 98888-7777");
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
      phone: "(11) 3456-7890",
      department: "Comercial",
      whatsapp: "(11) 98888-7777",
    });
    expect(await screen.findByText(/confirmar com “SIM”/)).toBeTruthy();
  });

  it("uploads a photo", async () => {
    const calls = mockFetch({
      "POST /api/v1/organizations/members/u2/avatar": () => ({ ...carla, avatar_url: "/api/v1/users/u2/avatar?v=1" }),
    });
    renderWithProviders(<MemberEditModal member={carla} isSelf={false} isAdmin onClose={vi.fn()} />);
    fireEvent.change(screen.getByTestId("avatar-input"), {
      target: { files: [new File(["png"], "foto.png", { type: "image/png" })] },
    });
    await screen.findByText("Foto atualizada");
    expect(calls.find((c) => c.method === "POST")?.body).toBeInstanceOf(FormData);
    expect(screen.getByRole("button", { name: /Trocar foto/ })).toBeTruthy();
  });

  it("a person editing themselves confirms WhatsApp by code, not here", () => {
    mockFetch({});
    renderWithProviders(<MemberEditModal member={carla} isSelf isAdmin={false} onClose={vi.fn()} />);
    expect(screen.queryByLabelText("Número do WhatsApp")).toBeNull();
    expect(screen.getByText(/confirmado por código/)).toBeTruthy();
  });
});
