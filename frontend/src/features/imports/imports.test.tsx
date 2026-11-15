import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { mockFetch, renderWithProviders } from "@/test/utils";

import { bestSheet, ColumnMappingStep, headersFromRow, mappingErrors } from "./ColumnMappingStep";
import { ambiguousItem, baseJob, completeItem, duplicateItem, itemsResponse } from "./fixtures.test-data";
import { ImportConfirmStep } from "./ImportConfirmStep";
import { ImportPreview } from "./ImportPreview";
import { ImportProgress } from "./ImportProgress";
import { ImportResult } from "./ImportResult";
import { ImportUploadStep } from "./ImportUploadStep";
import {
  filterItems,
  formatFullDate,
  getConfirmKey,
  itemSeverity,
  precheckFile,
  stepForStatus,
} from "./logic";
import type { ImportJob } from "./types";
import { ImportStepper } from "./ui";

// ---------------------------------------------------------------- pure logic

describe("import logic", () => {
  it("derives the wizard step from server status (survives reloads)", () => {
    expect(stepForStatus("UPLOADED", false)).toBe("analysis");
    expect(stepForStatus("CONFIGURATION_REQUIRED", false)).toBe("configure");
    expect(stepForStatus("READY_TO_IMPORT", false)).toBe("review");
    expect(stepForStatus("READY_TO_IMPORT", true)).toBe("confirm");
    expect(stepForStatus("COMPLETED_WITH_ERRORS", false)).toBe("result");
  });

  it("prechecks files on the client (backend still re-validates)", () => {
    expect(precheckFile(new File(["x"], "a.docx"), 10)).toMatch(/não suportado/);
    expect(precheckFile(new File([], "a.csv"), 10)).toMatch(/vazio/);
    expect(precheckFile(new File(["x".repeat(2048)], "a.csv"), 0.001)).toMatch(/limite/);
    expect(precheckFile(new File(["a;b"], "Planilha.XLSX"), 10)).toBeNull();
  });

  it("formats complete dates without timezone drift", () => {
    expect(formatFullDate("2026-11-20")).toBe("sexta-feira, 20 de novembro de 2026");
  });

  it("filters and classifies items by severity", () => {
    expect(itemSeverity(ambiguousItem)).toBe("error");
    expect(itemSeverity(completeItem)).toBe("ok");
    expect(filterItems(itemsResponse.items, "errors")).toHaveLength(2);
    expect(filterItems(itemsResponse.items, "complete")).toHaveLength(1);
  });

  it("keeps one idempotency key per job", () => {
    const a = getConfirmKey("job-x");
    expect(getConfirmKey("job-x")).toBe(a);
    expect(getConfirmKey("job-y")).not.toBe(a);
  });

  it("validates the column mapping", () => {
    expect(mappingErrors({ A: null })).toContain("Selecione a coluna que contém o título das tarefas.");
    expect(mappingErrors({ A: "title", B: "title" })).toContain("Cada campo do PULSE só pode receber uma coluna.");
    expect(mappingErrors({ A: "title", B: "due_date" })).toEqual([]);
    expect(headersFromRow(["Tarefa", "", "Tarefa"], 3)).toEqual(["Tarefa", "Coluna 2", "Tarefa (2)"]);
  });
});

// ---------------------------------------------------------------- upload / paste

describe("ImportUploadStep", () => {
  it("submits pasted text and reports the created job", async () => {
    const calls = mockFetch({
      "POST /api/v1/imports/text": () => ({ ...baseJob, status: "PROCESSING" }),
      "GET /api/v1/imports": () => ({ items: [] }),
    });
    const onCreated = vi.fn();
    renderWithProviders(<ImportUploadStep onCreated={onCreated} initialProjectId="p1" />);
    await userEvent.click(screen.getByRole("radio", { name: /Colar texto/ }));
    await userEvent.type(screen.getByLabelText("Texto para analisar"), "Enviar relatório até 20/11.");
    await userEvent.click(screen.getByRole("button", { name: /Analisar conteúdo/ }));
    await waitFor(() => expect(onCreated).toHaveBeenCalled());
    const post = calls.find((c) => c.method === "POST");
    expect(post?.body).toMatchObject({ text: "Enviar relatório até 20/11.", default_project_id: "p1" });
  });

  it("requires a destination project and can create one inline", async () => {
    const calls = mockFetch({
      "GET /api/v1/imports": () => ({ items: [] }),
      "POST /api/v1/projects": () => ({ id: "novo", name: "Loja Centro" }),
      "POST /api/v1/imports/text": () => ({ ...baseJob, status: "PROCESSING" }),
    });
    const onCreated = vi.fn();
    renderWithProviders(<ImportUploadStep onCreated={onCreated} />);
    await userEvent.click(screen.getByRole("radio", { name: /Colar texto/ }));
    await userEvent.type(screen.getByLabelText("Texto para analisar"), "Pintar fachada até 20/11.");
    await userEvent.click(screen.getByRole("button", { name: /Analisar conteúdo/ }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Escolha \(ou crie\) o projeto/);
    expect(calls.some((c) => c.url.includes("/imports/text"))).toBe(false);

    await userEvent.click(screen.getByRole("button", { name: /Novo projeto/ }));
    await userEvent.type(screen.getByLabelText("Nome do novo projeto"), "Loja Centro");
    await userEvent.click(screen.getByRole("button", { name: "Criar projeto" }));
    await waitFor(() => expect(screen.queryByLabelText("Nome do novo projeto")).toBeNull());
    await userEvent.click(screen.getByRole("button", { name: /Analisar conteúdo/ }));
    await waitFor(() => expect(onCreated).toHaveBeenCalled());
    expect(calls.find((c) => c.url.includes("/imports/text"))?.body).toMatchObject({ default_project_id: "novo" });
  });

  it("rejects unsupported files before uploading", async () => {
    mockFetch({ "GET /api/v1/imports": () => ({ items: [] }) });
    renderWithProviders(<ImportUploadStep onCreated={vi.fn()} />);
    const input = screen.getByTestId("import-file-input");
    fireEvent.change(input, { target: { files: [new File(["x"], "contrato.docx")] } });
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", expect.stringMatching(/Formato não suportado/));
  });

  it("uploads a file with progress through XHR", async () => {
    mockFetch({ "GET /api/v1/imports": () => ({ items: [] }) });
    const sent: FormData[] = [];
    class FakeXHR {
      upload: { onprogress: ((e: ProgressEvent) => void) | null } = { onprogress: null };
      status = 202;
      responseText = JSON.stringify({ ...baseJob, source_type: "CSV", status: "UPLOADED" });
      withCredentials = false;
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      open() {}
      send(body: FormData) {
        sent.push(body);
        this.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 100 } as ProgressEvent);
        setTimeout(() => this.onload?.(), 0);
      }
    }
    vi.stubGlobal("XMLHttpRequest", FakeXHR);
    const onCreated = vi.fn();
    renderWithProviders(<ImportUploadStep onCreated={onCreated} initialProjectId="p1" />);
    fireEvent.change(screen.getByTestId("import-file-input"), {
      target: { files: [new File(["Tarefa\nLigar"], "lista.csv", { type: "text/csv" })] },
    });
    expect(await screen.findByText("lista.csv")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: /Analisar conteúdo/ }));
    await waitFor(() => expect(onCreated).toHaveBeenCalled());
    expect((sent[0].get("file") as File).name).toBe("lista.csv");
  });
});

// ---------------------------------------------------------------- column mapping

describe("ColumnMappingStep", () => {
  const tabularJob: ImportJob = {
    ...baseJob,
    source_type: "XLSX",
    status: "CONFIGURATION_REQUIRED",
    original_filename: "controle.xlsx",
    sheets: [
      { name: "Resumo", row_count: 0, header_row: 1, headers: [], sample_rows: [], top_rows: [], suggested_mapping: {} },
      {
        name: "Tarefas",
        row_count: 2,
        header_row: 1,
        headers: ["Atividade", "Data limite", "Urgência"],
        sample_rows: [["Entregar relatório", "20/11/2026", "Alta"]],
        top_rows: [["Atividade", "Data limite", "Urgência"], ["Entregar relatório", "20/11/2026", "Alta"]],
        suggested_mapping: { Atividade: "title", "Data limite": "due_date", Urgência: "priority" },
      },
    ],
  };

  it("defaults to the sheet that looks like a task list, not the first tab", () => {
    const summary = { name: "Resumo", row_count: 1, header_row: 1, headers: ["Planilha"], sample_rows: [], top_rows: [], suggested_mapping: { Planilha: null } };
    expect(bestSheet([summary, tabularJob.sheets[1]])?.name).toBe("Tarefas");
  });

  it("selects the sheet, lets the user change the mapping and starts analysis", async () => {
    const calls = mockFetch({ "POST /api/v1/imports/job-1/analyze": () => ({ ...tabularJob, status: "PROCESSING" }) });
    renderWithProviders(<ColumnMappingStep job={tabularJob} onRestart={vi.fn()} />);
    // Empty sheet can't be picked; the populated one is preselected
    expect(screen.getByRole("button", { name: /Resumo/ })).toHaveProperty("disabled", true);
    expect(screen.getByRole("button", { name: /Tarefas/ }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByText("Entregar relatório")).toBeTruthy(); // sample values
    await userEvent.selectOptions(screen.getByLabelText("Campo do PULSE para a coluna Urgência"), "");
    await userEvent.click(screen.getByRole("button", { name: /Analisar 2 linhas/ }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    const body = calls.find((c) => c.method === "POST")?.body as Record<string, unknown>;
    expect(body.sheet_name).toBe("Tarefas");
    expect(body.column_mapping).toEqual({ Atividade: "title", "Data limite": "due_date", Urgência: null });
  });

  it("blocks analysis without a title column", async () => {
    const calls = mockFetch({});
    renderWithProviders(<ColumnMappingStep job={tabularJob} onRestart={vi.fn()} />);
    await userEvent.selectOptions(screen.getByLabelText("Campo do PULSE para a coluna Atividade"), "");
    await userEvent.click(screen.getByRole("button", { name: /Analisar/ }));
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", expect.stringMatching(/título/));
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });
});

// ---------------------------------------------------------------- progress

describe("ImportProgress", () => {
  it("shows processing state and processing errors", () => {
    const { rerender } = renderWithProviders(
      <ImportProgress job={{ ...baseJob, status: "PROCESSING" }} onReconfigure={vi.fn()} onRestart={vi.fn()} onCancel={vi.fn()} />,
    );
    expect(screen.getByText("Analisando o conteúdo…")).toBeTruthy();
    rerender(
      <ImportProgress
        job={{ ...baseJob, status: "FAILED", error_code: "PDF_NO_TEXT_LAYER", error_message: "Este PDF não possui texto selecionável." }}
        onReconfigure={vi.fn()}
        onRestart={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    expect(screen.getByRole("alert").textContent).toMatch(/não possui texto selecionável/);
    expect(screen.getByText("Nenhuma tarefa foi criada.")).toBeTruthy();
  });
});

// ---------------------------------------------------------------- preview

describe("ImportPreview", () => {
  const setup = () => {
    const calls = mockFetch({
      "PATCH /api/v1/imports/job-1/items/": () => itemsResponse,
      "GET /api/v1/organizations/members": () => [{ user_id: "u-joao", full_name: "João Silva", email: "joao@x.dev", role: "MEMBER", avatar_url: null }],
    });
    const onContinue = vi.fn();
    renderWithProviders(<ImportPreview job={baseJob} data={itemsResponse} onContinue={onContinue} />);
    return { calls, onContinue };
  };
  const patches = (calls: ReturnType<typeof mockFetch>) => calls.filter((c) => c.method === "PATCH");

  it("shows the summary, ambiguity alerts and blocks confirmation", () => {
    setup();
    expect(screen.getByText("Identificadas").nextSibling?.textContent).toBe("3");
    expect(screen.getAllByText("Com erros")[0].nextSibling?.textContent).toBe("2");
    expect(screen.getAllByText(/pode significar 20\/11 ou 27\/11/).length).toBeGreaterThan(0);
    expect(screen.getByText("Possível duplicidade")).toBeTruthy();
    expect(screen.getByRole("button", { name: /Revisar e confirmar/ })).toHaveProperty("disabled", true);
  });

  it("resolves an ambiguous date with one click", async () => {
    const { calls } = setup();
    await userEvent.click(screen.getByRole("button", { name: "Usar 27/11/2026" }));
    await waitFor(() => expect(patches(calls)).toHaveLength(1));
    expect(patches(calls)[0].url).toContain(`/items/${ambiguousItem.id}`);
    expect((patches(calls)[0].body as { data: { due_date: string } }).data.due_date).toBe("2026-11-27");
  });

  it("confirms a person only through an explicit click", async () => {
    const { calls } = setup();
    await userEvent.click(screen.getByRole("button", { name: /João Silva/ }));
    await waitFor(() => expect(patches(calls)).toHaveLength(1));
    expect((patches(calls)[0].body as { data: { assignee_id: string } }).data.assignee_id).toBe("u-joao");
  });

  it("supports partial selection and removal", async () => {
    const { calls } = setup();
    await userEvent.click(screen.getByRole("checkbox", { name: 'Importar "Ligar para fornecedor"' }));
    await waitFor(() => expect(patches(calls)).toHaveLength(1));
    expect(patches(calls)[0].body).toEqual({ selected: false });
    const card = screen.getByRole("listitem", { name: "Revisar contrato" });
    await userEvent.click(within(card).getByRole("button", { name: /Remover/ }));
    await waitFor(() => expect(patches(calls)).toHaveLength(2));
  });

  it("records an explicit duplicate decision", async () => {
    const { calls } = setup();
    await userEvent.click(screen.getByRole("button", { name: "Importar mesmo assim" }));
    await waitFor(() => expect(patches(calls)).toHaveLength(1));
    expect(patches(calls)[0].body).toEqual({ duplicate_decision: "IMPORT_ANYWAY" });
    expect(patches(calls)[0].url).toContain(duplicateItem.id);
  });

  it("edits an item in the inline editor", async () => {
    const { calls } = setup();
    const card = screen.getByRole("listitem", { name: "Ligar para fornecedor" });
    await userEvent.click(within(card).getByRole("button", { name: /Editar/ }));
    const title = within(card).getByLabelText("Título *");
    await userEvent.clear(title);
    await userEvent.type(title, "Ligar para o fornecedor de papel");
    await userEvent.type(within(card).getByLabelText("Novo item do checklist"), "Pedir orçamento{Enter}");
    await userEvent.click(within(card).getByRole("button", { name: "Salvar alterações" }));
    await waitFor(() => expect(patches(calls)).toHaveLength(1));
    const data = (patches(calls)[0].body as { data: { title: string; checklist: string[] } }).data;
    expect(data.title).toBe("Ligar para o fornecedor de papel");
    expect(data.checklist).toEqual(["Pedir orçamento"]);
  });

  it("filters to items with errors", async () => {
    setup();
    await userEvent.click(screen.getByRole("tab", { name: /Completas/ }));
    expect(screen.queryByText("Enviar a proposta")).toBeNull();
    expect(screen.getByText("Ligar para fornecedor")).toBeTruthy();
  });
});

// ---------------------------------------------------------------- confirm / result

describe("ImportConfirmStep and ImportResult", () => {
  it("summarizes and confirms", async () => {
    const onConfirm = vi.fn();
    const ready = { ...itemsResponse, summary: { ...itemsResponse.summary, with_errors: 0, can_confirm: true } };
    renderWithProviders(<ImportConfirmStep data={ready} confirming={false} error={null} onBack={vi.fn()} onConfirm={onConfirm} />);
    expect(screen.getByText("3 tarefas")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Importar 3 tarefas" }));
    expect(onConfirm).toHaveBeenCalledOnce();
  });

  it("never claims success when items failed", () => {
    const job: ImportJob = {
      ...baseJob,
      status: "COMPLETED_WITH_ERRORS",
      result: { created: 2, skipped: 0, failed: 1, dependencies_created: 0, dependencies_failed: 0 },
    };
    const data = {
      ...itemsResponse,
      items: [{ ...completeItem, result_status: "FAILED" as const, result_error: "Projeto removido" }],
    };
    renderWithProviders(<ImportResult job={job} data={data} onRestart={vi.fn()} />);
    expect(screen.getByRole("status").textContent).toBe("Importação concluída com falhas");
    expect(screen.getByText("Projeto removido")).toBeTruthy();
    expect(screen.getByText("Criadas").nextSibling?.textContent).toBe("2");
  });
});

describe("ImportStepper", () => {
  it("renders a compact mobile indicator and a full desktop stepper", () => {
    renderWithProviders(<ImportStepper current="review" steps={["source", "analysis", "review", "confirm", "result"]} />);
    expect(screen.getByText("Etapa 3 de 5")).toBeTruthy();
    expect(screen.getByRole("list").querySelector('[aria-current="step"]')?.textContent).toContain("Revisão");
  });
});
