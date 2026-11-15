# PULSE — Auditoria Inicial da Fase 05

**Escopo:** importação inteligente de tarefas a partir de XLSX, CSV, PDF textual e texto colado, com interpretação assistida, prévia editável e confirmação humana obrigatória.

Auditoria realizada em 2026-11-14, antes de qualquer alteração de código.

---

## 1. Modelos de domínio existentes

| Entidade | Arquivo | Observações relevantes para a importação |
| :--- | :--- | :--- |
| `Task` | `backend/app/models/task.py` | `title` (255), `description` (Text), `project_id`, `team_id`, `status`, `priority`, `position`, `version`, `start_at`, `due_at`, `due_has_time`, `created_by`. |
| `TaskAssignee` | idem | Responsável principal (`role="ASSIGNEE"`) e participantes. |
| `TaskChecklist` | idem | Itens com `position`, `assignee_id`. |
| `TaskDependency` | idem | Par único `(task_id, depends_on_task_id)`, detecção de ciclo no `TaskService`. |
| `TaskLabel` / `TaskLabelAssignment` | idem | Etiquetas organizacionais com nome único por organização. |
| `Project`, `ProjectMember`, `ProjectTeam` | `backend/app/models/project.py` | Projetos isolados por `organization_id`. |
| `Team`, `TeamMember` | `backend/app/models/team.py` | Equipes por organização. |
| `Membership` | `backend/app/models/organization.py` | Papéis `OWNER`/`ADMIN`/`MEMBER`/`VIEWER`; base para resolver responsáveis. |
| `ActivityLog` | `backend/app/models/audit.py` | Trilha de auditoria genérica (`entity_type`, `action`, `metadata_json`) — **reutilizada** para eventos de importação (sem criar `ImportAuditEvent`). |

**Conclusão:** nenhuma entidade de importação existia. O `TaskService.create_task` já concentra validação de projeto/equipe/responsável por organização, cálculo de `position`, agendamento de lembretes, notificação de atribuição e auditoria — a confirmação da importação **reutiliza esse serviço** em vez de inserir `Task` diretamente.

## 2. Prazos, lembretes e workers

- `TaskDeadlineService` (`backend/app/domain/deadline.py`) é a fonte única das regras de prazo. Prazos sem horário (`due_has_time=False`) expiram às 23:59:59 do dia local. **Lacuna:** não havia utilitário para converter "data local (+ horário opcional) em um fuso" para o instante UTC persistido. Foi adicionado ao próprio `TaskDeadlineService` (`to_storage_utc`) para não espalhar a regra.
- `ReminderSchedulerService.sync_task_reminders` é chamado por `TaskService.create_task`; tarefas importadas herdam lembretes automaticamente conforme as preferências do responsável.
- Worker existente (`app/workers/reminder_worker.py`): polling em PostgreSQL com `FOR UPDATE SKIP LOCKED`, Redis opcional. O worker de importação segue o mesmo padrão.
- **Achado:** `run_once()` do worker de lembretes faz `await redis_manager.get_client()`, mas `get_client()` é síncrono; o `TypeError` cai no `except` e o lock Redis nunca é usado (a segurança continua garantida pelo `SKIP LOCKED`). Registrado; fora do escopo desta fase.

## 3. Armazenamento

- `StorageProvider` (`backend/app/integrations/storage/base.py`) existia apenas como interface (`put_object`, `delete_object`), sem implementação nem leitura (`get_object`).
- `storage_provider="local"` em `config.py`, mas nenhum diretório configurado.
- **Decisão:** implementar `LocalPrivateStorageProvider` (diretório privado fora de qualquer pasta pública, chaves geradas pelo servidor, proteção contra path traversal) e adicionar `get_object`/`exists` à interface. Compatível com uma futura implementação S3/R2.

## 4. Autenticação e autorização

- `get_current_auth` resolve usuário + organização a partir do JWT (cookie `HttpOnly` ou Bearer) e valida a `Membership` ativa; `require_roles(...)` aplica RBAC.
- Escrita de tarefas exige `OWNER`/`ADMIN`/`MEMBER`. A importação adota a mesma regra; `VIEWER` não importa.
- Repositórios `TenantRepository` filtram por `organization_id` do contexto autenticado. A importação adiciona uma regra extra: um job só é visível ao criador ou a `OWNER`/`ADMIN` da mesma organização.

## 5. IA existente

- `AIProvider` (`backend/app/integrations/ai/base.py`) existia como interface abstrata `generate_structured(prompt, response_schema)`, sem implementações nem uso.
- `ai_provider="none"` e `ai_api_key=""` em `config.py`.
- **Decisão:** manter a interface e adicionar: (a) um interpretador local determinístico (padrão, sem envio de dados para fora), (b) um adaptador Anthropic (Claude) desabilitado por padrão e liberado somente com `AI_PROVIDER=anthropic`, chave configurada **e** `IMPORT_AI_EXTERNAL_ENABLED=true`.

## 6. Dependências Python

Instaladas antes desta fase: FastAPI, SQLAlchemy async, asyncpg, Alembic, Pydantic v2, Redis, PyJWT, Argon2, httpx, pytest.

Lacunas identificadas:

| Pacote | Motivo |
| :--- | :--- |
| `python-multipart` | Necessário para `UploadFile` no FastAPI (não estava instalado). |
| `openpyxl` | Leitura de XLSX em modo `read_only`/`data_only` (não avalia fórmulas nem executa macros). |
| `defusedxml` | Usado automaticamente pelo `openpyxl` para bloquear ataques de entidade XML (billion laughs / XXE). |
| `pypdf` | Extração de texto de PDF em Python puro (não executa JavaScript embutido). |
| `tzdata` | **Achado:** sem ele, `zoneinfo` falha no Windows e 5 testes da Fase 04 quebravam localmente. |
| `anthropic` | SDK oficial para o adaptador opcional de IA externa. |

## 7. Limites de upload e configuração

- Não existia nenhum limite de upload configurado nem rota de upload.
- Novos limites, todos ajustáveis por variável de ambiente, documentados em `docs/IMPORT-SECURITY.md`.

## 8. Frontend

- `CreateTaskModal` (React Hook Form + Zod) envia `due_at` em ISO; continua intacto. Recebe um atalho "Importar de arquivo ou texto".
- `apiRequest` sempre definia `Content-Type: application/json` quando havia corpo — **incompatível com `FormData`** (quebraria o boundary multipart). Ajustado para não definir o cabeçalho quando o corpo é `FormData`.
- Componentes reutilizáveis: `Button`, `Card`, `Input`, `Badge`/`DeadlineBadge`, `EmptyState`, `Skeleton`, `Toast`.
- Não havia infraestrutura de testes no frontend (sem Vitest/Testing Library).

## 9. Funcionalidade de importação iniciada?

Nenhuma. Apenas menções em `ROADMAP.md` e nas skills. Não havia rotas, modelos, migrações ou telas.

## 10. Estado da suíte de testes antes da fase

- Local (Windows): 6 falhas, 5 por ausência de `tzdata` e 1 instável.
- Container Docker: 19 aprovados, 1 falha — `test_calendar_events_digest_worker_status_and_tenant_isolation` cria uma tarefa com prazo "agora + 2h" e espera que ela vença "hoje" em `America/Sao_Paulo`; executado após as 22h locais, o prazo cai no dia seguinte. **Teste dependente do horário de execução**, corrigido nesta fase para usar um prazo garantidamente dentro do dia local.

## 11. Riscos identificados e mitigações

| Risco | Mitigação |
| :--- | :--- |
| IA inventar responsáveis, datas ou prioridades | Toda saída passa por guarda de evidência: valores sem trecho comprovável no texto de origem são descartados ou marcados como ambíguos; datas são reinterpretadas pelo parser determinístico. |
| Prompt injection no documento | Conteúdo tratado como dado delimitado; o modelo só produz JSON validado por schema; nenhuma ferramenta, consulta ou ação é exposta à IA. |
| Zip bomb / XML bomb em XLSX | Inspeção do ZIP antes de abrir (tamanho descompactado, taxa de compressão, número de entradas), `defusedxml`, rejeição de `vbaProject.bin`. |
| Duplicação de tarefas por duplo clique | Chave de idempotência por confirmação + transição atômica de estado (`compare-and-set`) + `created_task_id` por item. |
| Vazamento entre organizações | Jobs, itens e arquivos sempre filtrados por organização e criador; responsáveis/projetos revalidados no backend na confirmação. |
| Arquivos esquecidos em disco | Política de retenção aplicada pelo worker (arquivo original removido após extração/confirmação/cancelamento ou em no máximo 24h). |
