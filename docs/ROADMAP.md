# PULSE — Roadmap de Evolução

## Fase 01 — Fundação (Atual)
- Estrutura modular do backend (FastAPI, SQLAlchemy 2 Async, Alembic, Redis, Argon2, JWT).
- Motor inicial de prazos (`TaskDeadlineService`) e risco (`TaskRiskService`).
- Design System PULSE (Light/Dark, tokens semânticos, Motion, breakpoints).
- Infraestrutura Docker Compose (PostgreSQL + Redis + Backend).
- Documentação e suíte de testes base.

## Fase 02 — Primeira Experiência Visual & Autenticação (Concluída)
- Telas de Login e Registro integradas ao `/api/v1/auth` com cookies `HttpOnly` + `SameSite=Lax` e renovação automática.
- Layout principal responsivo (`Sidebar` retrátil no desktop/tablet, `Bottom Navigation` + `Drawer` no mobile).
- `Command Palette` (`Ctrl/Cmd + K`) e Criação Rápida (`N`).
- Dashboard operacional conectado a `/api/v1/dashboard/summary` (*Hoje, Atrasadas, Amanhã, Próximos 7 dias, Em risco*).
- Criação manual, listagem, atualização e exclusão de tarefas e projetos com isolamento multi-tenant.

## Fase 03 — Núcleo Avançado de Projetos, Tarefas, Kanban e Equipes (Concluída)
- Quadro Kanban com drag-and-drop (`@dnd-kit`), ordenação persistida (`position`), atualização otimista com rollback e controle de concorrência (`version`).
- `TaskDetailDrawer` em abas (*Visão geral, Checklist, Dependências, Comentários, Atividades*).
- Checklists persistentes, dependências entre tarefas (com detecção de ciclos DFS e bloqueio de conclusão com override auditado para `OWNER`/`ADMIN`), comentários, histórico de atividades e etiquetas organizacionais.
- Gestão completa de equipes, papéis (`OWNER`/`ADMIN`/`MEMBER`/`VIEWER`) e convites com token seguro (hash SHA-256, expiração, uso único e revogação).
- Projetos com indicadores calculados (`total_tasks`, `completed_tasks`, `open_tasks`, `overdue_tasks`, `at_risk_tasks`, `progress_percent`) e visão de detalhes (`/projects/:projectId`).
- Code splitting por rota com `React.lazy` + `Suspense`.

## Fase 04 — Calendário, Motor de Prazos e Notificações (Implementada)
- Calendário operacional completo (`/calendar`) com visualizações **Mês, Semana, Dia e Agenda**, filtros e resumo diário/semanal.
- Motor central de prazos (`TaskDeadlineService`) com suporte a fuso horário IANA e distinção entre prazo com data e prazo com hora.
- Motor automático de lembretes (`ReminderSchedulerService`) + worker assíncrono (`reminder_worker.py`) com PostgreSQL `FOR UPDATE SKIP LOCKED`, backoff exponencial e lock opcional via Redis.
- Central de notificações (`/notifications`), sino no topo com badge de não lidas e página de preferências (`/notifications/preferences`).
- Abstração de provedores de entrega (`InAppNotificationProvider` ativo; `WhatsAppProvider` / Evolution API e `EmailProvider` preparados como stubs sem entrega simulada).
- *Pendente para evolução futura:* Timeline cronológica dedicada e transporte HTTP real com Evolution API.

## Fase 05 — Importação Inteligente de Tarefas (Implementada)
- Importação de XLSX, CSV, PDF com texto e texto colado em `/import`, com prévia editável e confirmação humana obrigatória.
- Worker assíncrono (`import-worker`), validação por conteúdo real, proteção contra ZIP bomb/macros, armazenamento privado e política de retenção.
- Interpretação local determinística (padrão) e adaptador `AIProvider` → Anthropic opcional, com guarda de evidência (regra de não invenção) e *fallback*.
- Mapeamento de colunas, proveniência por campo, alertas de ambiguidade, duplicidades com decisão explícita, confirmação idempotente e falha parcial reportada.
- Integração com os motores de prazos e de lembretes existentes.
- *Não incluído:* OCR/PDF digitalizado, DOCX, tabelas em PDF.

## Fase 06 — Próxima (recomendada)
- Assistente contextual via `AIProvider` ("o que está em risco?", resumo de projeto) reaproveitando a guarda de evidência.
- DOCX e OCR para PDFs digitalizados/imagens na pipeline de importação.
- Importação direto para um novo projeto (criação de projeto confirmada na prévia).
- Gestão avançada de organizações e equipes SaaS.

