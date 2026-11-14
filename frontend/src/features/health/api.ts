import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "@/shared/lib/api-client";

export interface HealthStatus {
  status: "ok";
  service: string;
  environment: string;
}

export interface ReadinessStatus {
  status: "ready" | "degraded";
  database: "up" | "down";
  redis: "up" | "down";
}

export function useSystemHealth() {
  return useQuery({
    queryKey: ["system", "health"],
    queryFn: () => apiRequest<HealthStatus>("/health"),
    retry: 0,
  });
}

export function useSystemReadiness() {
  return useQuery({
    queryKey: ["system", "ready"],
    queryFn: () => apiRequest<ReadinessStatus>("/ready"),
    retry: 0,
  });
}

