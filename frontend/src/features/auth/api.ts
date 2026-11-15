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

export function loginUser(payload: LoginPayload): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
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
