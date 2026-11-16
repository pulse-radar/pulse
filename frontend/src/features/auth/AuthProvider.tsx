import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Navigate, useLocation } from "react-router-dom";

import { Skeleton } from "@/shared/ui";
import { apiRequest } from "@/shared/lib/api-client";

import {
  fetchMe,
  isMfaChallenge,
  loginUser,
  verifyLoginCode,
  type MfaChallenge,
  logoutUser,
  registerUser,
  type LoginPayload,
  type RegisterPayload,
} from "./api";
import type { AuthOrganization, AuthUser } from "./types";

function normalizeOrg(org: AuthOrganization | null): AuthOrganization | null {
  if (!org) return null;
  if (org.name.trim().toUpperCase() === "OPERÇÕES") {
    return { ...org, name: "OPERAÇÕES" };
  }
  return org;
}

interface AuthContextValue {
  user: AuthUser | null;
  organization: AuthOrganization | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  /** Resolves with a challenge when the 2-step code is still needed (then call verifyMfa). */
  login: (payload: LoginPayload) => Promise<MfaChallenge | null>;
  verifyMfa: (challengeId: string, code: string) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  logout: () => Promise<void>;
  updateOrganizationName: (name: string) => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [organization, setOrganization] = useState<AuthOrganization | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const clearSession = useCallback(() => {
    setUser(null);
    setOrganization(null);
    queryClient.clear();
  }, [queryClient]);

  useEffect(() => {
    let active = true;
    fetchMe()
      .then((res) => {
        if (!active) return;
        setUser(res.user);
        setOrganization(normalizeOrg(res.organization));
      })
      .catch(() => {
        if (!active) return;
        setUser(null);
        setOrganization(null);
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const onUnauthorized = () => {
      clearSession();
    };
    window.addEventListener("pulse:unauthorized", onUnauthorized);
    return () => window.removeEventListener("pulse:unauthorized", onUnauthorized);
  }, [clearSession]);

  const login = useCallback(async (payload: LoginPayload) => {
    const res = await loginUser(payload);
    if (isMfaChallenge(res)) return res;
    setUser(res.user);
    setOrganization(normalizeOrg(res.organization));
    return null;
  }, []);

  const verifyMfa = useCallback(async (challengeId: string, code: string) => {
    const res = await verifyLoginCode(challengeId, code);
    setUser(res.user);
    setOrganization(normalizeOrg(res.organization));
  }, []);

  const register = useCallback(async (payload: RegisterPayload) => {
    const res = await registerUser(payload);
    setUser(res.user);
    setOrganization(normalizeOrg(res.organization));
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutUser();
    } finally {
      clearSession();
    }
  }, [clearSession]);

  const updateOrganizationName = useCallback(async (name: string) => {
    const updated = await apiRequest<AuthOrganization>("/api/v1/organizations/current", {
      method: "PATCH",
      body: JSON.stringify({ name: name.trim() }),
    });
    setOrganization((prev) => (prev ? { ...prev, name: updated.name } : normalizeOrg(updated)));
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        organization,
        isLoading,
        isAuthenticated: user !== null,
        login,
        verifyMfa,
        register,
        logout,
        updateOrganizationName,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-[var(--bg-canvas)] p-6">
        <div className="w-full max-w-sm space-y-3">
          <Skeleton className="h-8 w-36" />
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  return <>{children}</>;
}

export function PublicOnlyRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-[var(--bg-canvas)] p-6">
        <Skeleton className="h-12 w-48" />
      </div>
    );
  }

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  return <>{children}</>;
}

