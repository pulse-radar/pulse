import type { ImportItem, ImportItemsResponse, ImportJob } from "./types";

export const baseJob: ImportJob = {
  id: "job-1",
  source_type: "TEXT",
  status: "REVIEW_REQUIRED",
  original_filename: null,
  file_size_bytes: 120,
  default_project_id: null,
  reference_date: "2026-11-14",
  timezone: "America/Sao_Paulo",
  interpreter: "local-heuristic-v1",
  uses_external_ai: false,
  sheets: [],
  encoding: null,
  delimiter: null,
  page_count: null,
  options: {},
  warnings: [],
  error_code: null,
  error_message: null,
  attempts: 1,
  result: null,
  reused: false,
  created_at: "2026-11-14T10:00:00Z",
  updated_at: "2026-11-14T10:00:00Z",
  analyzed_at: "2026-11-14T10:00:02Z",
  completed_at: null,
};

const emptyMentions = {
  assignee_mention: null,
  participant_mentions: [],
  project_mention: null,
  label_suggestions: [],
  dependency_mentions: [],
  assignee_candidates: [],
  project_candidates: [],
  dependency_candidates: [],
  notes: [],
};

export function makeItem(over: Partial<ImportItem> & { position: number }): ImportItem {
  return {
    id: `item-${over.position}`,
    selected: true,
    data: {
      title: `Tarefa ${over.position}`,
      description: null,
      project_id: null,
      assignee_id: null,
      priority: "MEDIUM",
      status: "TODO",
      start_date: null,
      start_time: null,
      due_date: null,
      due_time: null,
      checklist: [],
      label_ids: [],
      depends_on: [],
    },
    provenance: {},
    mentions: emptyMentions,
    warnings: [],
    duplicates: [],
    duplicate_decision: null,
    source_ref: "Texto",
    raw_excerpt: "trecho original",
    result_status: "PENDING",
    created_task_id: null,
    result_error: null,
    ...over,
  };
}

export const ambiguousItem = makeItem({
  position: 0,
  data: { ...makeItem({ position: 0 }).data, title: "Enviar a proposta", due_date: "2026-11-20" },
  provenance: {
    due_date: {
      source: "AMBIGUOUS",
      evidence: "próxima sexta",
      note: "\"próxima sexta\" pode significar 20/11 ou 27/11. Confirme a data.",
      alternatives: ["2026-11-20", "2026-11-27"],
    },
  },
  mentions: {
    ...emptyMentions,
    assignee_mention: "João",
    assignee_candidates: [{ user_id: "u-joao", full_name: "João Silva", email: "joao@x.dev", match: "PARTIAL" }],
  },
  warnings: [
    { code: "DATE_AMBIGUOUS", severity: "error", field: "due_date", message: "\"próxima sexta\" pode significar 20/11 ou 27/11. Confirme a data." },
    { code: "ASSIGNEE_UNCONFIRMED", severity: "warning", field: "assignee_id", message: "Confirme se \"João\" é João Silva." },
  ],
});

export const duplicateItem = makeItem({
  position: 1,
  data: { ...makeItem({ position: 1 }).data, title: "Revisar contrato" },
  duplicates: [{ task_id: "t-1", position: null, title: "Revisar contrato", due_at: null, project_name: null, score: 1, reasons: ["Mesmo título"] }],
  warnings: [{ code: "DUPLICATE_REVIEW_REQUIRED", severity: "error", field: "title", message: "Possível duplicidade encontrada." }],
});

export const completeItem = makeItem({
  position: 2,
  data: { ...makeItem({ position: 2 }).data, title: "Ligar para fornecedor", due_date: "2026-11-15", due_time: "09:00:00" },
  provenance: { due_date: { source: "INFERRED", evidence: "amanhã", note: null, alternatives: [] } },
});

export const itemsResponse: ImportItemsResponse = {
  items: [ambiguousItem, duplicateItem, completeItem],
  summary: { total: 3, selected: 3, complete: 1, with_warnings: 0, with_errors: 2, can_confirm: false },
};
