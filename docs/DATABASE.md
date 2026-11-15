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

## Evolução da Fase 05 (`0004_phase05_smart_import`)

- `import_jobs`: um job por importação — organização, criador, `source_type` (XLSX/CSV/PDF/TEXT), `status`, metadados do arquivo (nome sanitizado, tipo detectado, tamanho, SHA-256, `storage_key`), `reference_date` e `timezone` explícitos, `options_json` (aba, cabeçalho, mapeamento, formato de data), `extraction_meta_json`, `source_text`, interpretador usado, avisos, controle do worker (`attempts`, `locked_at`, `next_attempt_at`, `error_code`), confirmação (`confirm_idempotency_key` único por organização, `result_json`) e marcos de retenção (`file_deleted_at`, `data_purged_at`).
- `import_items`: itens da prévia — `position` único por job, `selected`, `data_json` editável, `provenance_json`, `mentions_json`, `warnings_json`, `duplicates_json`, `duplicate_decision`, `source_ref`, `raw_excerpt`, `result_status`, `created_task_id`, `result_error`.
- Binários não são gravados no banco (ficam no StorageProvider). A auditoria reutiliza `activity_logs` (`entity_type = IMPORT_JOB`). Retenção em `docs/IMPORT-RETENTION.md`.

## Evolução da Fase 04 (`0003_phase04_calendar_notif`)

- `users.timezone` e `organizations.default_timezone`: suporte a fuso horário IANA configurável por usuário com fallback para a organização (`America/Sao_Paulo` por padrão).
- `tasks.start_at` e `tasks.due_has_time`: suporte a intervalos/eventos no calendário e distinção entre prazo apenas com data (expira às `23:59:59` no fuso local) e prazo com horário exato.
- `task_reminders`: adicionado `user_id`, `max_attempts`, `last_error`, `next_retry_at` para processamento assíncrono resiliente com backoff exponencial.
- `notifications`: inbox interno de notificações por usuário/organização com `notification_type`, `status`, `payload_json`, `read_at` e `idempotency_key` único.
- `notification_preferences`: preferências individuais por organização/usuário (canais, antecedência de lembretes, resumo diário/semanal, horário de silêncio e alertas de risco/bloqueio).
- `notification_deliveries`: log de tentativas de entrega por canal (`IN_APP`, `WHATSAPP`, `EMAIL`) com status, `provider_message_id` e erro.
- `outbox_events`: tabela outbox transacional para publicação/processamento confiável de eventos.

## Evolução da Fase 03 (`0002_phase03_kanban_teams`)

- `tasks`: adição de `position` (ordenação na coluna Kanban), `version` (controle otimista de concorrência) e `team_id` (FK opcional para `teams`).
- `TaskStatus`: inclusão do estado `BLOCKED`.
- `task_checklists`: adição de `assignee_id` e `completed_at`.
- `task_labels`: adição de `description` e criação da tabela associativa `task_label_assignments`.
- `project_teams`: vínculo N:N entre `projects` e `teams`.
- `invitations`: convites seguros com `token_hash` (SHA-256), `role`, `expires_at`, `accepted_at` e `revoked_at`.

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

