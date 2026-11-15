import { Clock3 } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { Button, EmptyState } from "@/shared/ui";

export interface ComingSoonPageProps {
  title: string;
  description: string;
  plannedPhase: string;
}

export function ComingSoonPage({ title, description, plannedPhase }: ComingSoonPageProps) {
  const navigate = useNavigate();

  return (
    <div className="mx-auto max-w-xl py-8">
      <EmptyState
        icon={<Clock3 className="h-5 w-5" aria-hidden="true" />}
        title={`${title} · ${plannedPhase}`}
        description={description}
        action={
          <Button type="button" variant="secondary" onClick={() => navigate("/dashboard")}>
            Voltar ao Dashboard
          </Button>
        }
      />
    </div>
  );
}

