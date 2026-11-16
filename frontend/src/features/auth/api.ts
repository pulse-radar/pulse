import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "@/shared/lib/api-client";

import type { AuthMeResponse, AuthTokenResponse } from "./types";

export interface LoginPayload {
  email: string;
  password: string;
  remember_me: boolean;
}

export interface RegisterPayload {
  full_name: string;
  email: string;
  password: string;
  organization_name: string;
}

export function fetchMe(): Promise<AuthMeResponse> {
  return apiRequest<AuthMeResponse>("/api/v1/auth/me");
}

/** Password accepted, but a 6-digit code (WhatsApp or e-mail) is still needed. */
export interface MfaChallenge {
  mfa_required: true;
  challenge_id: string;
  channel: "WHATSAPP" | "EMAIL";
  destination: string;
}

export function isMfaChallenge(res: unknown): res is MfaChallenge {
  return Boolean(res && typeof res === "object" && (res as MfaChallenge).mfa_required === true);
}

export function loginUser(payload: LoginPayload): Promise<AuthTokenResponse | MfaChallenge> {
  return apiRequest<AuthTokenResponse | MfaChallenge>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function verifyLoginCode(challengeId: string, code: string): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>("/api/v1/auth/login/verify", {
    method: "POST",
    body: JSON.stringify({ challenge_id: challengeId, code }),
  });
}

export function resendLoginCode(challengeId: string): Promise<MfaChallenge> {
  return apiRequest<MfaChallenge>("/api/v1/auth/login/resend", {
    method: "POST",
    body: JSON.stringify({ challenge_id: challengeId }),
  });
}

export function registerUser(payload: RegisterPayload): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function logoutUser(): Promise<{ status: string }> {
  return apiRequest<{ status: string }>("/api/v1/auth/logout", {
    method: "POST",
  });
}


export function requestPasswordReset(email: string): Promise<{ status: string; message: string }> {
  return apiRequest("/api/v1/auth/password/forgot", { method: "POST", body: JSON.stringify({ email }) });
}

export function validateResetToken(token: string): Promise<{ valid: boolean }> {
  return apiRequest(`/api/v1/auth/password/reset/validate?token=${encodeURIComponent(token)}`);
}

export function resetPassword(token: string, newPassword: string): Promise<{ status: string; message: string }> {
  return apiRequest("/api/v1/auth/password/reset", {
    method: "POST",
    body: JSON.stringify({ token, new_password: newPassword }),
  });
}

/** Public sign-up open? (false while loading or on error: the link only shows when it is really open). */
export function useSignupOpen(): boolean {
  const q = useQuery({
    queryKey: ["signup-open"],
    queryFn: () => apiRequest<{ open: boolean }>("/api/v1/auth/signup"),
    staleTime: 10 * 60 * 1000,
    retry: false,
  });
  return q.data?.open === true;
}
