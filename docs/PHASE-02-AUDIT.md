# PULSE — Auditoria da Fase 02 (`docs/PHASE-02-AUDIT.md`)

Auditoria realizada antes da implementação da Fase 02 sobre o estado existente após a Fase 01.

## 1. Backend Existente

### Modelos (`backend/app/models/`)
- `User`, `Organization`, `Membership` já existem e suportam multi-tenancy com `role` (`OWNER`, `ADMIN`, `MEMBER`, `VIEWER`).
- `Project` e `ProjectMember` já possuem `organization_id`, `name`, `description`, `status`, `color`, `start_at`, `due_at`, `created_by`.
- `Task` já possui `organization_id`, `project_id`, `title`, `description`, `status`, `priority`, `due_at`, `completed_at`, `created_by`, `created_at`, `updated_at`.
- `TaskAssignee`, `TaskChecklist`, `TaskDependency`, `TaskComment`, `TaskAttachment`, `TaskLabel`, `ActivityLog` já estão mapeados na migração `0001_initial_foundation`.
- **Conclusão:** Não é necessária nova migração de schema para a Fase 02; a tabela `tasks` e `projects` já atendem aos campos iniciais.

### Autenticação e Multi-Tenancy Atual
- `app/core/security.py` implementa Argon2id (`argon2-cffi`) e JWT (`pyjwt`).
- `app/api/deps.py` (`get_current_auth`) valida `Authorization: Bearer`, mas ainda não lia cookies `HttpOnly`.
- `app/api/v1/auth.py` possui `/register`, `/login`, `/refresh`, `/me`, mas ainda não tinha `/logout`, `remember_me` nem emissão de cookies `HttpOnly`.
- `TenantRepository` existe em `app/repositories/base.py`, garantindo filtragem por `organization_id`.

### Endpoints Faltantes para a Fase 02
- `POST /api/v1/auth/logout`
- `GET /api/v1/organizations/members` (para seleção de responsável principal)
- `GET /api/v1/projects`, `POST /api/v1/projects`, `GET /api/v1/projects/{id}`
- `GET /api/v1/tasks`, `POST /api/v1/tasks`, `GET /api/v1/tasks/{id}`, `PATCH /api/v1/tasks/{id}`, `DELETE /api/v1/tasks/{id}`
- `GET /api/v1/dashboard/summary` (endpoint consolidado para evitar múltiplas chamadas do frontend)

## 2. Frontend Existente

- `tokens.css` e `global.css` já possuem tokens Light/Dark, fontes (`Plus Jakarta Sans`, `Inter`, `JetBrains Mono`), cores semânticas de prazo e animações `pulse-animate-today` / `pulse-animate-overdue` com suporte a `prefers-reduced-motion`.
- `shared/ui/` já possui `Button`, `DeadlineBadge`, `Card`, `Input`, `Skeleton`, `EmptyState`, `ThemeToggle`.
- `shared/lib/api-client.ts` ainda não enviava `credentials: "include"` nem tratava renovação automática em `401`.
- Ainda não existiam rotas protegidas, `AuthProvider`, layout responsivo com Sidebar/Bottom Nav, `CommandPalette`, modal de criação rápida de tarefa (`N`), nem Dashboard conectado à API.

