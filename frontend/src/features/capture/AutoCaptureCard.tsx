import { CalendarDays, ClipboardList, Copy, FolderInput, Inbox, Link2Off, Mail, RefreshCw, Unplug, Video, Zap } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { useProjects } from "@/features/tasks/api";
import { ApiError } from "@/shared/lib/api-client";
import { Button, Card, Input, useToast } from "@/shared/ui";

import {
  type CaptureEvent,
  type CaptureSettingsPayload,
  type CaptureStatus,
  useCaptureStatus,
  useConnectGoogle,
  useCreateMeetingLink,
  useDisconnectGoogle,
  useRevokeMeetingLink,
  useSaveCaptureSettings,
  useSyncNow,
} from "./api";

const SOURCE_LABEL: Record<CaptureEvent["source"], string> = {
  GMAIL: "Gmail",
  DRIVE: "Drive",
  MEETING: "Reunião",
  CALENDAR: "Agenda",
  CRONOGRAMA: "Cronograma",
};

const STATUS_LABEL: Record<CaptureEvent["status"], string> = {
  QUEUED: "Analisando…",
  CREATED: "Tarefa criada",
  REVIEW: "Aguardando revisão",
  UPDATED: "Atualizada",
  CANCELLED: "Cancelada",
  SKIPPED: "Já existia",
  FAILED: "Falhou",
};

interface Draft {
  mode: "AUTO" | "REVIEW";
  default_project_id: string;
  gmail_enabled: boolean;
  gmail_label: string;
  drive_enabled: boolean;
  drive_folder: string;
  meet_notes_enabled: boolean;
  calendar_enabled: boolean;
  calendar_id: string;
  calendar_keyword: string;
  cronograma_enabled: boolean;
  cronograma_file: string;
  cronograma_horizon_days: number;
}

function draftFrom(s: CaptureStatus): Draft {
  return {
    mode: s.mode,
    default_project_id: s.default_project_id ?? "",
    gmail_enabled: s.gmail_enabled,
    gmail_label: s.gmail_label,
    drive_enabled: s.drive_enabled,
    drive_folder: s.drive_folder_id ?? "",
    meet_notes_enabled: s.meet_notes_enabled,
    calendar_enabled: s.calendar_enabled,
    calendar_id: s.calendar_id,
    calendar_keyword: s.calendar_keyword ?? "",
    cronograma_enabled: s.cronograma_enabled,
    cronograma_file: s.cronograma_file_id ?? "",
    cronograma_horizon_days: s.cronograma_horizon_days,
  };
}

/** Only what changed, so the server does not re-validate untouched sources. */
export function settingsDiff(before: Draft, after: Draft): CaptureSettingsPayload {
  const out: CaptureSettingsPayload = {};
  if (after.mode !== before.mode) out.mode = after.mode;
  if (after.default_project_id !== before.default_project_id) {
    if (after.default_project_id) out.default_project_id = after.default_project_id;
    else out.clear_default_project = true;
  }
  if (after.gmail_label.trim() !== before.gmail_label) out.gmail_label = after.gmail_label.trim();
  if (after.drive_folder.trim() !== before.drive_folder) out.drive_folder = after.drive_folder.trim();
  if (after.calendar_id.trim() !== before.calendar_id) out.calendar_id = after.calendar_id.trim();
  if (after.calendar_keyword.trim() !== before.calendar_keyword) out.calendar_keyword = after.calendar_keyword.trim();
  if (after.cronograma_file.trim() !== before.cronograma_file) out.cronograma_file = after.cronograma_file.trim();
  if (after.cronograma_horizon_days !== before.cronograma_horizon_days && after.cronograma_horizon_days >= 0) {
    out.cronograma_horizon_days = after.cronograma_horizon_days;
  }
  for (const key of ["gmail_enabled", "drive_enabled", "meet_notes_enabled", "calendar_enabled", "cronograma_enabled"] as const) {
    if (after[key] !== before[key]) out[key] = after[key];
  }
  return out;
}

function errorText(err: unknown): string {
  return err instanceof ApiError ? err.message : "Tente novamente.";
}

function SourceRow(props: {
  icon: ReactNode;
  title: string;
  description: string;
  checked: boolean;
  realtime: boolean;
  onToggle: (v: boolean) => void;
  children?: ReactNode;
}) {
  return (
    <div className="rounded-[var(--radius-sm)] border border-[var(--border-default)] p-3">
      <label className="flex cursor-pointer items-start gap-3">
        <input
          type="checkbox"
          className="mt-1 h-4 w-4 accent-[var(--accent-primary)]"
          checked={props.checked}
          onChange={(e) => props.onToggle(e.target.checked)}
        />
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2 text-sm font-semibold">
            {props.icon}
            {props.title}
            {props.checked && (
              <span className="inline-flex items-center gap-1 rounded-full bg-[var(--bg-surface-muted)] px-2 py-0.5 text-[10px] font-medium text-[var(--text-secondary)]">
                <Zap className="h-3 w-3" aria-hidden="true" />
                {props.realtime ? "Tempo real" : "A cada minuto"}
              </span>
            )}
          </span>
          <span className="mt-0.5 block text-xs text-[var(--text-secondary)]">{props.description}</span>
        </span>
      </label>
      {props.checked && props.children && <div className="mt-3 grid gap-3 pl-7 sm:grid-cols-2">{props.children}</div>}
    </div>
  );
}

/** Profile: tasks that arrive by themselves from Gmail, Drive, Google Agenda and meetings. */
export function AutoCaptureCard() {
  const { toast } = useToast();
  const status = useCaptureStatus();
  const projects = useProjects();
  const connect = useConnectGoogle();
  const save = useSaveCaptureSettings();
  const syncNow = useSyncNow();
  const disconnect = useDisconnectGoogle();
  const createLink = useCreateMeetingLink();
  const revokeLink = useRevokeMeetingLink();
  const [params, setParams] = useSearchParams();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [meetingUrl, setMeetingUrl] = useState<string | null>(null);

  const data = status.data;
  useEffect(() => {
    if (data?.recent) setDraft(draftFrom(data));
  }, [data]);

  // Back from Google's consent screen.
  useEffect(() => {
    const result = params.get("captura");
    if (!result) return;
    if (result === "conectada") toast({ type: "success", title: "Conta Google conectada", description: "Agora escolha o que deve virar tarefa." });
    else if (result === "erro") toast({ type: "error", title: "Não foi possível conectar", description: params.get("motivo") ?? "" });
    const next = new URLSearchParams(params);
    next.delete("captura");
    next.delete("motivo");
    setParams(next, { replace: true });
  }, [params, setParams, toast]);

  if (!data?.recent || !draft) {
    return (
      <Card>
        <h2 className="text-base font-bold">Captura automática de tarefas</h2>
        <p className="mt-2 text-sm text-[var(--text-muted)]">Carregando…</p>
      </Card>
    );
  }

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft({ ...draft, [key]: value });
  const changes = settingsDiff(draftFrom(data), draft);
  const dirty = Object.keys(changes).length > 0;
  const googleOk = data.google_status === "ACTIVE";

  const onConnect = () =>
    connect.mutate(undefined, {
      onSuccess: ({ url }) => window.location.assign(url),
      onError: (err) => toast({ type: "error", title: "Não foi possível conectar", description: errorText(err) }),
    });
  const onSave = () =>
    save.mutate(changes, {
      onSuccess: () => toast({ type: "success", title: "Captura atualizada" }),
      onError: (err) => toast({ type: "error", title: "Não foi possível salvar", description: errorText(err) }),
    });
  const onSync = () =>
    syncNow.mutate(undefined, {
      onSuccess: () => toast({ type: "success", title: "Sincronizado", description: "Novidades aparecem em instantes." }),
    });
  const onCreateLink = () =>
    createLink.mutate(undefined, {
      onSuccess: (s) => setMeetingUrl(s ? s.meeting_webhook_url : null),
      onError: (err) => toast({ type: "error", title: "Não foi possível gerar", description: errorText(err) }),
    });
  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast({ type: "success", title: "Link copiado" });
    } catch {
      toast({ type: "error", title: "Copie manualmente", description: text });
    }
  };

  return (
    <Card id="captura">
      <h2 className="flex items-center gap-2 text-base font-bold">
        <Inbox className="h-4 w-4 text-[var(--accent-primary)]" aria-hidden="true" />
        Captura automática de tarefas
      </h2>
      <p className="mt-1 text-sm text-[var(--text-secondary)]">
        E-mails marcados, documentos numa pasta, anotações de reunião e compromissos da agenda viram tarefas no PULSE
        sozinhos, sem duplicar o que já existe.
      </p>

      {/* Google account */}
      <div className="mt-4 rounded-[var(--radius-sm)] bg-[var(--bg-surface-muted)] p-3">
        {!data.google_available ? (
          <p className="text-sm text-[var(--text-secondary)]">
            A conexão com o Google ainda não foi configurada no servidor (veja docs/AUTO-CAPTURE.md). O link de reuniões
            abaixo já funciona.
          </p>
        ) : data.connected ? (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className={googleOk ? "text-[var(--state-completed-fg)]" : "text-[var(--state-overdue-fg)]"}>●</span>
            <span>
              Conectado como <strong>{data.google_email ?? "conta Google"}</strong>
            </span>
            <div className="ml-auto flex flex-wrap gap-2">
              {!googleOk && (
                <Button type="button" size="sm" loading={connect.isPending} onClick={onConnect}>
                  Reconectar
                </Button>
              )}
              <Button type="button" size="sm" variant="secondary" loading={syncNow.isPending} onClick={onSync} disabled={!googleOk}>
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Sincronizar agora
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                loading={disconnect.isPending}
                onClick={() => window.confirm("Desconectar o Google? As fontes param de criar tarefas.") && disconnect.mutate()}
              >
                <Unplug className="h-3.5 w-3.5" aria-hidden="true" />
                Desconectar
              </Button>
            </div>
            {data.google_error && <p className="w-full text-xs text-[var(--state-overdue-fg)]">{data.google_error}</p>}
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <p className="flex-1 text-sm text-[var(--text-secondary)]">
              Conecte sua conta Google para ligar Gmail, Drive, Meet e Agenda. O PULSE só lê; nunca envia nem apaga nada.
            </p>
            <Button type="button" size="sm" loading={connect.isPending} onClick={onConnect}>
              Conectar conta Google
            </Button>
          </div>
        )}
      </div>

      {data.connected && googleOk && (
        <div className="mt-4 space-y-3">
          {data.cronograma_owner && !draft.cronograma_enabled ? (
            <div className="rounded-[var(--radius-sm)] border border-[var(--border-default)] p-3 text-sm">
              <span className="flex items-center gap-2 font-semibold">
                <ClipboardList className="h-4 w-4" aria-hidden="true" />
                Cronogramas IDECAN/IDIB
              </span>
              <span className="mt-0.5 block text-xs text-[var(--text-secondary)]">
                Já capturados por {data.cronograma_owner} para todo o espaço de trabalho.
              </span>
            </div>
          ) : (
            <SourceRow
              icon={<ClipboardList className="h-4 w-4" aria-hidden="true" />}
              title="Cronogramas IDECAN/IDIB (boletim diário)"
              description="Cada certame vira um projeto e cada etapa do cronograma vira uma tarefa, sem responsável. Retificou a data, a tarefa muda; etapa removida, tarefa cancelada. Vale para todo o espaço de trabalho."
              checked={draft.cronograma_enabled}
              realtime={data.realtime_drive_calendar}
              onToggle={(v) => set("cronograma_enabled", v)}
            >
              <div className="sm:col-span-2">
                <Input
                  label="Link do cronogramas.json (ou do alertas_2026.csv) no Drive"
                  placeholder="https://drive.google.com/file/d/…"
                  value={draft.cronograma_file}
                  onChange={(e) => set("cronograma_file", e.target.value)}
                  helperText={data.cronograma_file_name ? `Arquivo atual: ${data.cronograma_file_name}` : undefined}
                />
              </div>
              <div className="flex flex-col gap-1.5 sm:col-span-2">
                <label htmlFor="cronograma-horizon" className="text-xs font-medium text-[var(--text-secondary)]">
                  Quando criar as tarefas
                </label>
                <select
                  id="cronograma-horizon"
                  value={draft.cronograma_horizon_days}
                  onChange={(e) => set("cronograma_horizon_days", Number(e.target.value))}
                  className="min-h-11 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm"
                >
                  <option value={0}>Assim que o cronograma for publicado ou retificado (todas as etapas futuras)</option>
                  <option value={7}>Só 7 dias antes da etapa (como o boletim diário)</option>
                  <option value={15}>Só 15 dias antes da etapa</option>
                  <option value={30}>Só 30 dias antes da etapa</option>
                </select>
              </div>
            </SourceRow>
          )}

          <SourceRow
            icon={<Mail className="h-4 w-4" aria-hidden="true" />}
            title="Gmail"
            description={`Aplique o marcador “${draft.gmail_label || "PULSE"}” a um e-mail (ou crie um filtro no Gmail) e ele vira tarefa.`}
            checked={draft.gmail_enabled}
            realtime={data.realtime_gmail}
            onToggle={(v) => set("gmail_enabled", v)}
          >
            <Input label="Marcador do Gmail" value={draft.gmail_label} onChange={(e) => set("gmail_label", e.target.value)} />
          </SourceRow>

          <SourceRow
            icon={<FolderInput className="h-4 w-4" aria-hidden="true" />}
            title="Pasta do Google Drive"
            description="Documentos, PDFs e textos colocados nesta pasta são lidos e as ações viram tarefas."
            checked={draft.drive_enabled}
            realtime={data.realtime_drive_calendar}
            onToggle={(v) => set("drive_enabled", v)}
          >
            <div className="sm:col-span-2">
              <Input
                label="Link ou ID da pasta"
                placeholder="https://drive.google.com/drive/folders/…"
                value={draft.drive_folder}
                onChange={(e) => set("drive_folder", e.target.value)}
                helperText={data.drive_folder_name ? `Pasta atual: ${data.drive_folder_name}` : undefined}
              />
            </div>
          </SourceRow>

          <SourceRow
            icon={<Video className="h-4 w-4" aria-hidden="true" />}
            title="Anotações de reunião do Google Meet"
            description="Quando o Meet salva as anotações (Gemini) ou a transcrição no Drive, os itens de “Próximas etapas” viram tarefas."
            checked={draft.meet_notes_enabled}
            realtime={data.realtime_drive_calendar}
            onToggle={(v) => set("meet_notes_enabled", v)}
          />

          <SourceRow
            icon={<CalendarDays className="h-4 w-4" aria-hidden="true" />}
            title="Google Agenda"
            description="Compromissos viram tarefas com o mesmo horário e acompanham a agenda: remarcou, a tarefa muda; cancelou, ela é cancelada."
            checked={draft.calendar_enabled}
            realtime={data.realtime_drive_calendar}
            onToggle={(v) => set("calendar_enabled", v)}
          >
            <Input
              label="Agenda"
              helperText="“primary” é a sua agenda principal"
              value={draft.calendar_id}
              onChange={(e) => set("calendar_id", e.target.value)}
            />
            <Input
              label="Só eventos com a palavra (opcional)"
              placeholder="ex.: #tarefa"
              value={draft.calendar_keyword}
              onChange={(e) => set("calendar_keyword", e.target.value)}
            />
          </SourceRow>
        </div>
      )}

      {data.connected && googleOk && (
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <fieldset>
            <legend className="text-xs font-medium text-[var(--text-secondary)]">Quando algo chegar</legend>
            <label className="mt-2 flex items-start gap-2 text-sm">
              <input type="radio" className="accent-[var(--accent-primary)]" name="capture-mode" checked={draft.mode === "AUTO"} onChange={() => set("mode", "AUTO")} />
              <span>Criar a tarefa na hora</span>
            </label>
            <label className="mt-1 flex items-start gap-2 text-sm">
              <input type="radio" className="accent-[var(--accent-primary)]" name="capture-mode" checked={draft.mode === "REVIEW"} onChange={() => set("mode", "REVIEW")} />
              <span>
                Deixar para eu revisar em <Link to="/import" className="underline">Importar tarefas</Link>
              </span>
            </label>
          </fieldset>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="capture-project" className="text-xs font-medium text-[var(--text-secondary)]">
              Projeto padrão (opcional)
            </label>
            <select
              id="capture-project"
              value={draft.default_project_id}
              onChange={(e) => set("default_project_id", e.target.value)}
              className="min-h-11 rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface)] px-3 text-sm"
            >
              <option value="">Sem projeto</option>
              {projects.data?.items.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      )}

      {dirty && (
        <div className="mt-4 flex gap-2">
          <Button type="button" size="sm" loading={save.isPending} onClick={onSave}>
            Salvar captura
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => setDraft(draftFrom(data))}>
            Descartar
          </Button>
        </div>
      )}

      {/* Meetings from any tool */}
      <div className="mt-5 border-t border-[var(--border-default)] pt-4">
        <h3 className="flex items-center gap-2 text-sm font-semibold">
          <Video className="h-4 w-4" aria-hidden="true" />
          Reuniões de outras ferramentas (Zoom, Teams, Fireflies, tl;dv…)
        </h3>
        <p className="mt-1 text-xs text-[var(--text-secondary)]">
          Cole este link no webhook da ferramenta (ou num Zap/cenário do Make). Envie JSON com <code>title</code> e{" "}
          <code>action_items</code> (lista de textos ou objetos com <code>text</code>, <code>assignee</code>, <code>due</code>), ou
          o texto das ações.
        </p>
        {meetingUrl ? (
          <div className="mt-2 space-y-2">
            <input
              aria-label="Link do webhook de reuniões"
              readOnly
              value={meetingUrl}
              onFocus={(e) => e.target.select()}
              className="w-full rounded-[var(--radius-sm)] border border-[var(--border-default)] bg-[var(--bg-surface-muted)] px-3 py-2 font-mono text-xs"
            />
            <p className="text-xs text-[var(--text-muted)]">Guarde agora: por segurança ele só aparece uma vez.</p>
            <Button type="button" size="sm" variant="ghost" onClick={() => copy(meetingUrl)}>
              <Copy className="h-4 w-4" aria-hidden="true" />
              Copiar link
            </Button>
          </div>
        ) : (
          <div className="mt-2 flex flex-wrap items-center gap-2">
            {data.meeting_webhook_active && data.meeting_webhook_created_at && (
              <span className="text-xs text-[var(--text-muted)]">
                Link ativo desde {new Date(data.meeting_webhook_created_at).toLocaleDateString("pt-BR")}.
              </span>
            )}
            <Button type="button" size="sm" variant="secondary" loading={createLink.isPending} onClick={onCreateLink}>
              {data.meeting_webhook_active ? "Gerar novo link" : "Gerar link de reuniões"}
            </Button>
            {data.meeting_webhook_active && (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => window.confirm("Desativar o link? As ferramentas param de enviar reuniões.") && revokeLink.mutate()}
              >
                <Link2Off className="h-3.5 w-3.5" aria-hidden="true" />
                Desativar link
              </Button>
            )}
          </div>
        )}
      </div>

      {data.recent.length > 0 && (
        <div className="mt-5 border-t border-[var(--border-default)] pt-4">
          <h3 className="text-sm font-semibold">Últimas capturas</h3>
          <ul className="mt-2 divide-y divide-[var(--border-default)]">
            {data.recent.map((ev) => (
              <li key={`${ev.source}-${ev.created_at}-${ev.title}`} className="flex items-center gap-3 py-2 text-sm">
                <span className="w-24 shrink-0 text-xs font-medium text-[var(--text-muted)]">{SOURCE_LABEL[ev.source]}</span>
                <span className="min-w-0 flex-1 truncate">
                  {ev.link ? (
                    <a href={ev.link} target="_blank" rel="noreferrer" className="hover:underline">
                      {ev.title ?? "Sem título"}
                    </a>
                  ) : (
                    ev.title ?? "Sem título"
                  )}
                </span>
                {ev.status === "REVIEW" && ev.import_job_id ? (
                  <Link to={`/import/${ev.import_job_id}`} className="shrink-0 text-xs font-medium text-[var(--accent-primary)]">
                    Revisar
                  </Link>
                ) : (
                  <span className="shrink-0 text-xs text-[var(--text-secondary)]">
                    {STATUS_LABEL[ev.status]}
                    {ev.tasks_created > 1 ? ` (${ev.tasks_created})` : ""}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}
