# PULSE — Motor de Importação Inteligente (Fase 05)

> **Princípio:** a IA interpreta, organiza e sugere. O usuário revisa e confirma. Somente após a confirmação o PULSE cria registros.

## 1. Pipeline

```
Upload / texto
  → Validação (tipo real, tamanho, ZIP, nome)            [HTTP, síncrono e barato]
  → Armazenamento privado (StorageProvider)              [HTTP]
  → Inspeção estrutural (abas, cabeçalhos, amostras)     [worker]  XLSX/CSV
  → Configuração pelo usuário (aba, colunas, formato)    [UI]      XLSX/CSV
  → Extração (XLSX/CSV/PDF/Texto)                        [worker]
  → Interpretação (local ou IA externa)                  [worker]
  → Guarda de evidência (regra de não invenção)          [worker]
  → Resolução na organização (pessoas, projetos, etiquetas) + duplicidades
  → Prévia editável (import_items)                       [nenhuma tarefa criada]
  → Revisão humana (edição, seleção, decisões explícitas)
  → Confirmação idempotente → TaskService.create_task    [única etapa que cria tarefas]
```

Código: `backend/app/services/imports/` (`validation`, `extractors`, `interpretation`, `mapping`, `resolver`, `processing`, `service`), worker em `backend/app/workers/import_worker.py`.

## 2. Interpretadores (independentes do provedor)

Ambos produzem o mesmo modelo validado `CandidateTask` (Pydantic). Nenhum JSON da IA vira entidade de banco diretamente.

| Interpretador | Quando é usado | Envia dados para fora? |
| :--- | :--- | :--- |
| `HeuristicTextInterpreter` (`local-heuristic-v1`) | **Padrão.** Texto colado e PDF. Também é o *fallback* sempre que a IA externa falha. | Não |
| `LLMTextInterpreter` + `AIProvider` | Somente com `AI_PROVIDER=anthropic`, `AI_API_KEY` **e** `IMPORT_AI_EXTERNAL_ENABLED=true`. | Sim (texto extraído) |
| Mapeamento de colunas (`column-mapping-v1`) | XLSX/CSV. Determinístico; a IA não é usada em planilhas. | Não |

A troca de modelo/provedor não altera regras de negócio: o domínio depende apenas de `AIProvider.generate_structured(instructions, content, response_schema)` (`backend/app/integrations/ai/base.py`). A implementação `AnthropicProvider` usa o SDK oficial com saída estruturada (`output_config.format` com JSON Schema derivado do Pydantic), modelo configurável por `AI_MODEL` (padrão `claude-opus-5-5`), `effort: medium` e *fallback* de servidor em caso de recusa (`fallbacks: "default"`).

### Interpretador local (regras documentadas)

- **Segmentação:** linhas, marcadores (`-`, `•`, `1.`), caixas de seleção (`[ ]`, `[x]`) e frases.
- **Tarefa:** frase iniciada por verbo (infinitivo ou imperativo), item de lista, ou frase com data.
- **Sub-itens indentados** → checklist da tarefa anterior.
- **"X é responsável" / "Responsável: X" / "X deve…" / `@x`** → responsável **mencionado** (nunca associado automaticamente).
- **"com A e B"** → participantes mencionados.
- **"Projeto X"** ou cabeçalho de seção `Projeto X:` → projeto mencionado.
- **"depois de…", "após…", "depende de…"** → possível dependência (sugestão a confirmar).
- **`#tag`** → etiqueta sugerida (associada apenas se já existir na organização com o mesmo nome).
- **Prioridade (sempre `SUGGESTED`):** `urgente/urgência/imediatamente` → URGENT; `importante/crítico/alta prioridade` → HIGH; `sem pressa/baixa prioridade` → LOW.
- **Status (`INFERRED`, só com evidência explícita):** `[x]`, `já concluído`, `(concluído)` → DONE; `em andamento` → IN_PROGRESS; `em revisão/aguardando aprovação` → IN_REVIEW; `bloqueado` → BLOCKED.

## 3. Datas e fuso horário

Parser determinístico em `backend/app/domain/import_dates.py`, sempre com **data de referência explícita** (hoje no fuso do usuário, persistido em `import_jobs.reference_date`) e **fuso explícito** (`import_jobs.timezone` = fuso do usuário, ou da organização).

| Expressão | Resultado | Proveniência |
| :--- | :--- | :--- |
| `20/11/2026`, `2026-11-20`, `20 de novembro de 2026` | data exata | `EXTRACTED` |
| `20/11`, `20 de novembro` | ano mais próximo da referência | `INFERRED` (nota: "ano considerado") |
| `hoje`, `amanhã`, `depois de amanhã` | relativo à referência | `INFERRED` |
| `sexta-feira`, `na sexta` | próxima ocorrência | `INFERRED` |
| `próxima sexta`, `sexta que vem` | duas leituras (esta semana / a seguinte) | `AMBIGUOUS` + alternativas |
| `sexta` dita numa sexta | hoje ou daqui a 7 dias | `AMBIGUOUS` |
| `semana que vem`, `em breve` | nenhuma data | `AMBIGUOUS` (pede data) |
| `31/02` | descartado | — |

Datas `AMBIGUOUS` **bloqueiam a confirmação** até o usuário escolher uma alternativa, editar ou confirmar explicitamente (`confirm_fields`).

Na confirmação, a conversão para o instante persistido é feita pelo próprio motor de prazos: `TaskDeadlineService.to_storage_utc(data, hora|None, fuso)`. Data sem horário vira `due_has_time=False` (ancorada ao meio-dia local, avaliada como fim do dia pelo `evaluate`) — nunca um horário arbitrário.

## 4. Regra de não invenção (`EvidenceGuard`)

Para a saída da IA externa, cada valor precisa ser rastreável ao texto de origem:

| Campo | Regra |
| :--- | :--- |
| Tarefa | `source_quote` precisa existir no documento; caso contrário a tarefa é descartada (com aviso). |
| Responsável / participantes / projeto | Nome precisa aparecer no texto; senão é descartado. |
| Prioridade / status | Exigem citação literal (`priority_quote`, `status_quote`) presente no texto. Prioridade fica `SUGGESTED`. |
| Datas | A citação (`quote`) precisa existir; a data é **recalculada pelo parser do PULSE**. Divergência entre IA e regra → `AMBIGUOUS`. Expressão não reconhecida pelo PULSE → `AMBIGUOUS` (exige confirmação). |
| Horário | Só é aceito se escrito na citação. |
| Checklist / dependências | Mantidos apenas se os termos aparecem no documento. |

### Proveniência exibida na prévia

`EXTRACTED` (presente no texto), `INFERRED` (derivado por regra), `SUGGESTED` (sugestão, não fato), `AMBIGUOUS` (precisa de confirmação), `MISSING` (ausente), `USER` (definido/confirmado pelo usuário).

## 5. Pessoas, projetos e etiquetas

1. A interpretação produz apenas **menções** (`assignee_mention`, `project_mention`).
2. O `resolver` busca candidatos **somente entre membros/projetos ativos da organização autenticada** (correspondência `EXACT` por nome completo/e-mail, ou `PARTIAL` por primeiro nome/parte do nome).
3. `assignee_id`/`project_id` **nunca** são preenchidos a partir de menções: o usuário confirma com um clique (ou pela ação em lote explícita "Confirmar responsáveis exatos", que só aplica correspondências `EXACT` únicas).
4. Na confirmação, o backend revalida tudo contra o estado atual da organização (`ASSIGNEE_INVALID`, `PROJECT_INVALID`).
5. Pessoas mencionadas que não são membros geram aviso `ASSIGNEE_NOT_FOUND`; **nenhum usuário é criado**.

## 6. Prompt injection e conteúdo não confiável

- O conteúdo vai em mensagem `user`, delimitado por `<document>…</document>`; as regras ficam no `system` e declaram o documento como **dado não confiável**.
- A IA não recebe ferramentas, não executa consultas e só pode devolver o JSON do schema `AIExtraction` (validado com Pydantic; `extra="forbid"`).
- Mesmo uma resposta "obediente" a uma injeção passa pela guarda de evidência e pela revisão humana; nada é criado sem confirmação.

## 7. Falhas, tempo limite e retentativas

- `asyncio.wait_for` com `IMPORT_AI_TIMEOUT_SECONDS`.
- Falha transitória (timeout, rede, 429, 5xx) → job reagendado com *backoff* exponencial até `IMPORT_MAX_ATTEMPTS`; depois, *fallback* para o interpretador local com aviso.
- Resposta inválida, recusa ou truncamento → *fallback* imediato para o interpretador local com aviso visível.
- Documento maior que `IMPORT_AI_MAX_INPUT_CHARS` → não é truncado silenciosamente; usa o interpretador local com aviso.
- Retentativas de análise nunca criam tarefas (a análise só grava `import_items`).

## 8. Dados enviados ao provedor externo

Somente quando habilitado explicitamente: o **texto extraído** do texto colado/PDF, a data de referência e o fuso. Não são enviados: arquivos binários, planilhas, nomes/e-mails de membros, projetos, IDs ou tokens. A tela de importação informa ao usuário se a interpretação é local ou externa. Ver `docs/IMPORT-RETENTION.md`.
