import { FileQuestion, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";

import { useCancelImport, useConfirmImport, useImportCapabilities, useImportItems, useImportJob } from "@/features/imports/api";
import { ColumnMappingStep } from "@/features/imports/ColumnMappingStep";
import { ImportConfirmStep } from "@/features/imports/ImportConfirmStep";
import { ImportPreview } from "@/features/imports/ImportPreview";
import { ImportProgress } from "@/features/imports/ImportProgress";
import { ImportResult } from "@/features/imports/ImportResult";
import { ImportUploadStep } from "@/features/imports/ImportUploadStep";
import { getConfirmKey, isTabular, stepForStatus, type ImportStep } from "@/features/imports/logic";
import { ImportStepper } from "@/features/imports/ui";
import { ApiClientError } from "@/shared/lib/api-client";
import { Button, Card, EmptyState, Skeleton, useToast } from "@/shared/ui";

const ALL_STEPS: ImportStep[] = ["source", "configure", "analysis", "review", "confirm", "result"];
const TEXT_STEPS: ImportStep[] = ["source", "analysis", "review", "confirm", "result"];
const ITEM_STATES = new Set(["REVIEW_REQUIRED", "READY_TO_IMPORT", "IMPORTING", "COMPLETED", "COMPLETED_WITH_ERRORS"]);

export function ImportPage() {
  const { jobId } = useParams<{ jobId?: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { toast } = useToast();
  const capabilities = useImportCapabilities();
  const job = useImportJob(jobId);
  const status = job.data?.status;
  const items = useImportItems(jobId, Boolean(status && ITEM_STATES.has(status)));
  const confirm = useConfirmImport(jobId ?? "none");
  const cancel = useCancelImport(jobId ?? "none");

  const [wantsConfirm, setWantsConfirm] = useState(false);
  const [reconfigure, setReconfigure] = useState(false);
  const [confirmError, setConfirmError] = useState<string | null>(null);

  useEffect(() => {
    setWantsConfirm(false);
    setReconfigure(false);
    setConfirmError(null);
  }, [jobId]);
  useEffect(() => {
    if (status === "PROCESSING") setReconfigure(false);
  }, [status]);

  const restart = () => navigate("/import");

  const step: ImportStep = !jobId
    ? "source"
    : job.data
      ? reconfigure && isTabular(job.data.source_type)
        ? "configure"
        : stepForStatus(job.data.status, wantsConfirm)
      : "analysis";
  const steps = job.data && !isTabular(job.data.source_type) ? TEXT_STEPS : ALL_STEPS;

  const doConfirm = () => {
    if (!job.data || confirm.isPending) return;
    setConfirmError(null);
    confirm.mutate(getConfirmKey(job.data.id), {
      onSuccess: (res) => {
        toast({
          type: res.failed ? "info" : "success",
          title: res.failed ? "Importação concluída com falhas" : "Tarefas importadas",
          description: `${res.created} criadas${res.failed ? ` · ${res.failed} com erro` : ""}`,
        });
        void job.refetch();
      },
      onError: (e) => {
        setConfirmError(e instanceof Error ? e.message : "Não foi possível concluir a importação.");
        void job.refetch();
        void items.refetch();
      },
    });
  };

  const renderBody = () => {
    if (!jobId) {
      return (
        <ImportUploadStep
          capabilities={capabilities.data}
          initialProjectId={searchParams.get("project_id")}
          onCreated={(created) => {
            if (created.reused) {
              toast({ type: "info", title: "Importação retomada", description: "Este conteúdo já estava em análise." });
            }
            navigate(`/import/${created.id}`);
          }}
        />
      );
    }
    if (job.isLoading) {
      return (
        <Card className="space-y-3 p-6">
          <Skeleton className="h-6 w-48" />
          <Skeleton className="h-24 w-full" />
        </Card>
      );
    }
    if (job.isError || !job.data) {
      const notFound = job.error instanceof ApiClientError && job.error.status === 404;
      return (
        <EmptyState
          icon={<FileQuestion className="h-5 w-5" aria-hidden="true" />}
          title={notFound ? "Importação não encontrada" : "Não conseguimos carregar a importação"}
          description={notFound ? "Ela pode ter expirado pela política de retenção ou pertencer a outra conta." : "Verifique sua conexão e tente novamente."}
          action={
            notFound ? (
              <Button onClick={restart}>
                <Upload className="h-4 w-4" aria-hidden="true" />
                Nova importação
              </Button>
            ) : (
              <Button onClick={() => void job.refetch()}>Tentar novamente</Button>
            )
          }
        />
      );
    }
    const j = job.data;
    switch (step) {
      case "configure":
        return <ColumnMappingStep job={j} capabilities={capabilities.data} onRestart={restart} />;
      case "analysis":
        return (
          <ImportProgress
            job={j}
            onRestart={restart}
            onReconfigure={() => setReconfigure(true)}
            cancelling={cancel.isPending}
            onCancel={() =>
              cancel.mutate(undefined, {
                onSuccess: () => toast({ type: "info", title: "Importação cancelada" }),
                onError: (e) => toast({ type: "error", title: "Não foi possível cancelar", description: e instanceof Error ? e.message : undefined }),
              })
            }
          />
        );
      case "review":
      case "confirm":
        if (items.isLoading || !items.data) {
          return items.isError ? (
            <EmptyState
              icon={<FileQuestion className="h-5 w-5" aria-hidden="true" />}
              title="Não conseguimos carregar a prévia"
              description="A prévia está salva. Tente novamente em instantes."
              action={<Button onClick={() => void items.refetch()}>Tentar novamente</Button>}
            />
          ) : (
            <div className="space-y-3">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-28 w-full" />
              <Skeleton className="h-28 w-full" />
            </div>
          );
        }
        return step === "review" ? (
          <ImportPreview job={j} data={items.data} onContinue={() => setWantsConfirm(true)} />
        ) : (
          <ImportConfirmStep
            data={items.data}
            confirming={confirm.isPending || j.status === "IMPORTING"}
            error={confirmError}
            onBack={() => setWantsConfirm(false)}
            onConfirm={doConfirm}
          />
        );
      case "result":
        return <ImportResult job={j} data={items.data} onRestart={restart} />;
      default:
        return null;
    }
  };

  return (
    <div className="space-y-5">
      <Card className="p-4 sm:p-5">
        <ImportStepper current={step} steps={steps} />
      </Card>
      {renderBody()}
    </div>
  );
}
