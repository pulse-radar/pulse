import { Hourglass } from "lucide-react";

import { Card, Skeleton } from "@/shared/ui";

import { usePendingApprovals } from "./api";
import { ApprovalBanner } from "./ApprovalBanner";

/** Manager dashboard: everything waiting for approval, approve/send back in place. */
export function PendingApprovalsCard() {
  const pending = usePendingApprovals();
  const items = pending.data ?? [];
  return (
    <Card>
      <h2 className="flex items-center gap-2 text-base font-bold">
        <Hourglass className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
        Aguardando aprovação
        {items.length > 0 && (
          <span className="rounded-full bg-[var(--accent-primary-subtle)] px-2 py-0.5 text-[11px] font-semibold text-[var(--accent-primary)]">
            {items.length}
          </span>
        )}
      </h2>
      {pending.isLoading && <Skeleton className="mt-3 h-20" />}
      {pending.isSuccess && items.length === 0 && (
        <p className="mt-2 text-sm text-[var(--text-muted)]">Nada esperando por você. 👍</p>
      )}
      <ul aria-label="Tarefas aguardando aprovação" className="mt-3 space-y-3">
        {items.map((t) => (
          <li key={t.id} className="space-y-1.5">
            <p className="text-sm font-semibold text-[var(--text-primary)]">
              {t.title}
              {t.assignee && <span className="ml-2 text-xs font-normal text-[var(--text-muted)]">· {t.assignee.full_name}</span>}
            </p>
            <ApprovalBanner task={t} isManager compact />
          </li>
        ))}
      </ul>
    </Card>
  );
}
