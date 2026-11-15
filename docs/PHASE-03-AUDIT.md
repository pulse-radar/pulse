# PULSE — Auditoria da Fase 03 (`docs/PHASE-03-AUDIT.md`)

Auditoria técnica realizada antes da implementação do núcleo avançado de projetos, tarefas, Kanban e equipes.

## 1. O que já existe (após Fase 02)
- **Modelos e Migration `0001_initial_foundation`:**
  - `users`, `organizations`, `memberships` (com papéis `OWNER`, `ADMIN`, `MEMBER`, `VIEWER`).
  - `teams`, `team_members`.
  - `projects`, `project_members`.
  - `tasks`, `task_assignees`, `task_checklists`, `task_dependencies`, `task_comments`, `task_attachments`, `task_labels`, `activity_logs`.
- **Autenticação & Multi-Tenancy:**
  - Cookies `HttpOnly` + `SameSite=Lax` (`pulse_access_token`, `pulse_refresh_token`) + fallback `Authorization: Bearer`.
  - `get_current_auth` valida assinatura JWT, expiração, revogação no Redis (`jti`), usuário ativo, membership ativa e organização ativa.
  - `TenantRepository` impõe `organization_id` em consultas.
- **Frontend:**
  - `AppShell` responsivo (Sidebar retrátil desktop/tablet, Bottom Nav + Drawer mobile), `CommandPalette`, `CreateTaskModal`, `TaskDetailDrawer`, `TaskCard`, `DashboardPage`, `TasksPage`, `ProjectsPage`.
  - `TanStack Query` com invalidação em `["tasks"]`, `["projects"]`, `["dashboard"]`.

## 2. O que está incompleto ou precisa de evolução
- **`tasks`:** faltam colunas `position` (ordenação no Kanban), `version` (controle otimista de concorrência) e `team_id` (atribuição opcional a equipe).
- **`TaskStatus`:** adicionar `BLOCKED` como status de execução explícito (compatível com coluna `String(32)` sem quebrar dados existentes).
- **`task_checklists`:** faltam `completed_at` e `assignee_id`.
- **`task_labels`:** falta `description` e falta a tabela de associação `task_label_assignments` (N:N entre `tasks` e `task_labels`).
- **Equipes & Projetos:** falta `project_teams` para associar equipes a projetos.
- **Convites:** falta tabela `invitations` com `token_hash` (SHA-256), validade, revogação e uso único.
- **Dependências:** tabela `task_dependencies` existe, mas sem serviço de detecção de ciclos, verificação de bloqueio ao concluir/mover ou endpoints.
- **Comentários & Participantes:** tabelas existem, mas sem endpoints nem UI nas abas do `TaskDetailDrawer`.
- **Bundle Frontend:** `vite build` da Fase 02 gerou chunk único de `529.51 kB`; adotar `React.lazy` + `Suspense` por rota.

## 3. Decisões de Domínio e Arquitetura
- **Checklists vs Subtarefas:** Checklists representam etapas internas da tarefa (`task_checklists`). Subtarefas independentes (com status, prazo e card próprios) ficam para fase futura para evitar complexidade prematura de árvore de tarefas.
- **Drag-and-drop:** Adotar `@dnd-kit/core`, `@dnd-kit/sortable` e `@dnd-kit/utilities` (totalmente compatíveis com React 18.3 + TypeScript 5.6, com suporte a teclado e toque).
- **Concorrência:** `tasks.version` incrementado a cada atualização; `PATCH /tasks/{id}` e `POST /tasks/{id}/move` aceitam `expected_version` e retornam `409 VERSION_CONFLICT` em caso de edição simultânea conflitante.

## 4. Riscos de Migração e Compatibilidade
- A migration `0002_phase03_kanban_teams_invites` adiciona colunas com `server_default` seguro (`position=0`, `version=1`) e novas tabelas sem apagar ou alterar dados existentes, garantindo `upgrade` e `downgrade` seguros.

