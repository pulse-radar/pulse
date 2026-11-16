import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { TaskItem } from "@/features/tasks/types";
import { apiRequest } from "@/shared/lib/api-client";

export function usePendingApprovals(enabled = true) {
  return useQuery({
    queryKey: ["approvals", "pending"],
    queryFn: () => apiRequest<TaskItem[]>("/api/v1/approvals/pending"),
    enabled,
  });
}

export function useDecideApproval() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, approve, note }: { taskId: string; approve: boolean; note?: string | null }) =>
      apiRequest<TaskItem>(`/api/v1/approvals/${taskId}`, { method: "POST", body: JSON.stringify({ approve, note: note ?? null }) }),
    onSuccess: (updated) => {
      qc.setQueryData(["task", updated.id], updated);
      void qc.invalidateQueries({ queryKey: ["approvals"] });
      void qc.invalidateQueries({ queryKey: ["tasks"] });
      void qc.invalidateQueries({ queryKey: ["task", updated.id, "comments"] });
      void qc.invalidateQueries({ queryKey: ["task", updated.id, "activities"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

/** Toast text when a completion was turned into an approval request. */
export function wentToApproval(before: Pick<TaskItem, "approval_status">, after: Pick<TaskItem, "approval_status" | "status">) {
  return after.approval_status === "PENDING" && after.status === "IN_REVIEW" && before.approval_status !== "PENDING";
}
