# PULSE — Segurança da Importação

## Validação de arquivos (`backend/app/services/imports/validation.py`)

| Verificação | Comportamento | Código |
| :--- | :--- | :--- |
| Tamanho | Leitura limitada a `IMPORT_MAX_FILE_BYTES + 1` bytes; `Content-Length` excessivo é recusado antes da leitura. | `FILE_TOO_LARGE` (413) |
| Vazio | — | `FILE_EMPTY` |
| Extensão | Somente `.xlsx`, `.csv`, `.pdf`. | `UNSUPPORTED_FORMAT` |
| Tipo real | Detectado pelo conteúdo (assinatura ZIP `PK\x03\x04`, `%PDF-`, texto sem NUL e sem assinaturas binárias). Deve coincidir com a extensão. O `Content-Type` do navegador é ignorado. | `FILE_TYPE_MISMATCH` |
| Integridade XLSX | ZIP válido, `[Content_Types].xml` e `xl/workbook.xml` presentes, `testzip()` sem erros. | `FILE_CORRUPTED` |
| ZIP bomb | Soma descompactada ≤ `IMPORT_XLSX_MAX_UNCOMPRESSED_BYTES`; taxa de compressão por entrada ≤ `IMPORT_XLSX_MAX_COMPRESSION_RATIO`; nº de entradas ≤ `IMPORT_XLSX_MAX_ZIP_ENTRIES`; caminhos internos absolutos/`..` recusados. | `FILE_TOO_COMPLEX` / `FILE_TOO_LARGE` |
| Macros | `vbaProject.bin` → recusado. Nada é executado: fórmulas não são avaliadas, links externos não são carregados. | `FILE_HAS_MACROS` |
| XML malicioso | `defusedxml` ativo no `openpyxl` (XXE / billion laughs). | `FILE_CORRUPTED` |
| PDF | `%%EOF` obrigatório; protegido por senha recusado; JavaScript ignorado (pypdf só lê texto). | `FILE_CORRUPTED` / `PDF_ENCRYPTED` |
| Nome do arquivo | Apenas para exibição: sem diretórios (`/`, `\`), sem caracteres de controle/reservados, máx. 120 caracteres. | — |

## Armazenamento

- `LocalPrivateStorageProvider` grava em `STORAGE_LOCAL_ROOT` (Docker: volume `pulse_import_storage`), **nunca servido por rota HTTP**.
- Chave gerada pelo servidor: `imports/{organization_id}/{job_id}/original.bin`. O nome enviado pelo usuário nunca compõe o caminho.
- Toda chave é validada por regex e resolvida dentro da raiz (`Path.resolve` + checagem de ancestral) — path traversal é recusado (`StorageError`).
- Binários nunca vão para o PostgreSQL.

## Multi-tenant e autorização

- Todas as rotas `/api/v1/imports/*` exigem autenticação; criação/edição/confirmação exigem papel `OWNER`/`ADMIN`/`MEMBER` (`VIEWER` não importa).
- Jobs e itens são sempre filtrados por `organization_id` do contexto autenticado **e** por criador (exceto `OWNER`/`ADMIN`). IDs de outras organizações retornam 404.
- Projeto de destino, projeto/responsável/etiquetas por item e dependências são revalidados no backend na edição e **novamente na confirmação** (`PROJECT_INVALID`, `ASSIGNEE_INVALID`, `LABEL_INVALID`, `DEPENDENCY_INVALID`).
- A criação usa o `TaskService` existente, que repete as validações de organização.

## Concorrência, idempotência e abuso

- **Confirmação idempotente:** o cliente envia `idempotency_key` (gerada uma vez por job e persistida em `sessionStorage`). Mesma chave após conclusão → resultado armazenado é reenviado (`replayed: true`), sem novas tarefas. Chave diferente após conclusão → 409.
- **Duplo clique / requisições concorrentes:** transição atômica `UPDATE … WHERE status IN (REVIEW_REQUIRED, READY_TO_IMPORT)` + `SELECT … FOR UPDATE` no PostgreSQL. Testado com 3 confirmações simultâneas: um único conjunto de tarefas criado.
- Itens já criados (`created_task_id`) nunca são recriados.
- **Rate limit:** `IMPORT_RATE_LIMIT_PER_HOUR` por usuário/organização (Redis; *fail-open* se o Redis cair) + máximo de `IMPORT_MAX_ACTIVE_JOBS_PER_USER` jobs em processamento (PostgreSQL, sempre aplicado).
- **Análise equivalente:** mesmo arquivo (SHA-256) ou mesmo texto do mesmo usuário com job ainda ativo → o job existente é retomado em vez de criar outro.

## Logs e dados sensíveis

- Logs registram apenas IDs de job, códigos de erro e tipos de exceção — nunca conteúdo de documentos, nomes ou texto extraído.
- Mensagens de erro ao usuário são genéricas e em português; stack traces não são expostos.
- Conteúdo de arquivos e respostas da IA são tratados como dados não confiáveis (ver `docs/AI-IMPORT-ENGINE.md` §6).
