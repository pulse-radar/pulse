import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiRequest } from "@/shared/lib/api-client";

export interface WhatsAppMe {
  enabled: boolean;
  available: boolean;
  phone: string | null;
  verified: boolean;
  is_platform_admin: boolean;
  individual_allowed: boolean;
}

export type GatewayState = "disabled" | "idle" | "connecting" | "pairing" | "connected" | "logged_out" | "error";

export interface GatewayStatus {
  provider: string;
  state: GatewayState;
  qr_svg: string | null;
  qr_generated_at: string | null;
  phone: string | null;
  last_error: string | null;
}

const ME_KEY = ["whatsapp", "me"] as const;
const GATEWAY_KEY = ["whatsapp", "gateway"] as const;

export function useWhatsAppMe() {
  return useQuery({
    queryKey: ME_KEY,
    queryFn: () => apiRequest<WhatsAppMe>("/api/v1/whatsapp/me"),
  });
}

export function useRequestWhatsAppCode() {
  return useMutation({
    mutationFn: (phone: string) =>
      apiRequest<{ phone: string; expires_in_minutes: number }>("/api/v1/whatsapp/me/phone", {
        method: "POST",
        body: JSON.stringify({ phone }),
      }),
  });
}

export function useVerifyWhatsAppCode() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (code: string) =>
      apiRequest<WhatsAppMe>("/api/v1/whatsapp/me/verify", { method: "POST", body: JSON.stringify({ code }) }),
    onSuccess: (me) => {
      queryClient.setQueryData(ME_KEY, me);
      void queryClient.invalidateQueries({ queryKey: ["notifications", "preferences"] });
    },
  });
}

export function useRemoveWhatsAppPhone() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiRequest<WhatsAppMe>("/api/v1/whatsapp/me/phone", { method: "DELETE" }),
    onSuccess: (me) => {
      queryClient.setQueryData(ME_KEY, me);
      void queryClient.invalidateQueries({ queryKey: ["notifications", "preferences"] });
    },
  });
}

export function useGatewayStatus(enabled: boolean) {
  return useQuery({
    queryKey: GATEWAY_KEY,
    queryFn: () => apiRequest<GatewayStatus>("/api/v1/whatsapp/admin/status"),
    enabled,
    // Poll fast while a QR code is on screen / the session is coming up.
    refetchInterval: (query) => {
      const state = query.state.data?.state;
      return state === "pairing" || state === "connecting" ? 2500 : 15000;
    },
  });
}

function useGatewayAction(path: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiRequest<GatewayStatus>(`/api/v1/whatsapp/admin/${path}`, { method: "POST" }),
    onSuccess: (status) => {
      queryClient.setQueryData(GATEWAY_KEY, status);
      void queryClient.invalidateQueries({ queryKey: ME_KEY });
    },
  });
}

export const useGatewayConnect = () => useGatewayAction("connect");
export const useGatewayLogout = () => useGatewayAction("logout");

export function useGatewayTest() {
  return useMutation({
    mutationFn: (phone: string) =>
      apiRequest<{ status: string }>("/api/v1/whatsapp/admin/test", { method: "POST", body: JSON.stringify({ phone }) }),
  });
}

// ---------------------------------------------------------------- groups
export type GroupTargetType = "TEAM" | "PROJECT" | "ORGANIZATION";

export interface WhatsAppGroupLink {
  id: string;
  target_type: GroupTargetType;
  target_id: string;
  target_name: string | null;
  group_name: string;
  enabled: boolean;
  digest_hour: number;
  digest_minute: number;
  weekdays_only: boolean;
  timezone: string;
  last_digest_on: string | null;
  last_error: string | null;
}

export interface GroupLinkCreate {
  target_type: GroupTargetType;
  target_id?: string;
  invite_link: string;
  digest_hour: number;
  digest_minute: number;
  weekdays_only: boolean;
}

const GROUPS_KEY = ["whatsapp", "groups"] as const;

export function useWhatsAppGroups(enabled: boolean) {
  return useQuery({
    queryKey: GROUPS_KEY,
    queryFn: () => apiRequest<WhatsAppGroupLink[]>("/api/v1/whatsapp/groups"),
    enabled,
  });
}

export function useLinkWhatsAppGroup() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: GroupLinkCreate) =>
      apiRequest<WhatsAppGroupLink>("/api/v1/whatsapp/groups", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: GROUPS_KEY }),
  });
}

export function useUpdateWhatsAppGroup() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...payload }: { id: string } & Partial<Pick<WhatsAppGroupLink, "enabled" | "digest_hour" | "digest_minute" | "weekdays_only">>) =>
      apiRequest<WhatsAppGroupLink>(`/api/v1/whatsapp/groups/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: GROUPS_KEY }),
  });
}

export function useUnlinkWhatsAppGroup() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiRequest<void>(`/api/v1/whatsapp/groups/${id}`, { method: "DELETE" }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: GROUPS_KEY }),
  });
}

export function useSendGroupDigestNow() {
  return useMutation({
    mutationFn: (id: string) => apiRequest<{ status: string }>(`/api/v1/whatsapp/groups/${id}/send-now`, { method: "POST" }),
  });
}
