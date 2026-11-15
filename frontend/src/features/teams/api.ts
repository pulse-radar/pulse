import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { AuthTokenResponse } from "@/features/auth/types";
import type {
  InvitationInfo,
  InvitationItem,
  OrganizationMember,
  TeamItem,
} from "@/features/tasks/types";
import { apiRequest } from "@/shared/lib/api-client";

export function useTeams() {
  return useQuery({
    queryKey: ["teams"],
    queryFn: () => apiRequest<TeamItem[]>("/api/v1/teams"),
  });
}

export function useCreateTeam() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { name: string; description?: string }) =>
      apiRequest<TeamItem>("/api/v1/teams", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["teams"] });
    },
  });
}

export function useDeleteTeam() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (teamId: string) =>
      apiRequest<void>(`/api/v1/teams/${teamId}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["teams"] });
    },
  });
}

export function useAddTeamMember() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      teamId,
      userId,
      role = "MEMBER",
    }: {
      teamId: string;
      userId: string;
      role?: string;
    }) =>
      apiRequest<TeamItem>(`/api/v1/teams/${teamId}/members`, {
        method: "POST",
        body: JSON.stringify({ user_id: userId, role }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["teams"] });
    },
  });
}

export function useRemoveTeamMember() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ teamId, userId }: { teamId: string; userId: string }) =>
      apiRequest<TeamItem>(`/api/v1/teams/${teamId}/members/${userId}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["teams"] });
    },
  });
}

export function useUpdateMemberRole() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: string }) =>
      apiRequest<OrganizationMember>(`/api/v1/organizations/members/${userId}/role`, {
        method: "PATCH",
        body: JSON.stringify({ role }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["organization", "members"] });
    },
  });
}

export function useInvitations(enabled = true) {
  return useQuery({
    queryKey: ["invitations"],
    queryFn: () => apiRequest<InvitationItem[]>("/api/v1/invitations"),
    enabled,
  });
}

export function useCreateInvitation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { email: string; role: string; expires_in_days?: number }) =>
      apiRequest<InvitationItem>("/api/v1/invitations", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["invitations"] });
    },
  });
}

export function useRevokeInvitation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (invitationId: string) =>
      apiRequest<void>(`/api/v1/invitations/${invitationId}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["invitations"] });
    },
  });
}

export function useInvitationInfo(token: string | null) {
  return useQuery({
    queryKey: ["invitation-info", token],
    queryFn: () =>
      apiRequest<InvitationInfo>(
        `/api/v1/invitations/info?token=${encodeURIComponent(token ?? "")}`,
      ),
    enabled: Boolean(token),
    retry: false,
  });
}

export function useAcceptInvitation() {
  return useMutation({
    mutationFn: (payload: { token: string; full_name?: string; password?: string }) =>
      apiRequest<AuthTokenResponse>("/api/v1/invitations/accept", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  });
}
