# PULSE — Banco de Dados e Migrações

## Engine e Driver

- **Banco:** PostgreSQL 16
- **Driver:** `asyncpg` via SQLAlchemy 2.x Async
- **Migrações:** Alembic (`backend/alembic/`)

## Entidades da Fundação (`0001_initial_foundation`)

### Núcleo de Identidade e Multi-Tenancy
- `users`: credenciais Argon2id, perfil e status.
- `organizations`: workspace pessoal ou corporativo (tenant).
- `memberships`: vínculo `user_id` + `organization_id` + `role` (`OWNER`, `ADMIN`, `MEMBER`, `VIEWER`).
- `teams` / `team_members`: equipes dentro da organização.

### Projetos e Tarefas
- `projects` / `project_members`: projetos com período, prazo geral e membros.
- `tasks`: núcleo operacional com `status`, `priority`, `due_at`, `completed_at` e `organization_id`.
- `task_assignees`, `task_checklists`, `task_dependencies`, `task_comments`, `task_attachments`, `task_labels`.

### Lembretes, Notificações e Auditoria
- `task_reminders`: agendamento idempotente (`uq_task_reminder_idempotent`).
- `notification_events`: registro de envios com `idempotency_key`, tentativas e erros.
- `activity_logs`: trilha de auditoria por organização, ator e entidade.

## Comandos Alembic

```bash
cd backend
# Aplicar todas as migrações
alembic upgrade head

# Reverter última migração
alembic downgrade -1

# Criar nova migração
alembic revision --autogenerate -m "descricao_clara"
```

