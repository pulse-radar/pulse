# PULSE — Roadmap de Evolução

## Fase 01 — Fundação (Atual)
- Estrutura modular do backend (FastAPI, SQLAlchemy 2 Async, Alembic, Redis, Argon2, JWT).
- Motor inicial de prazos (`TaskDeadlineService`) e risco (`TaskRiskService`).
- Design System PULSE (Light/Dark, tokens semânticos, Motion, breakpoints).
- Infraestrutura Docker Compose (PostgreSQL + Redis + Backend).
- Documentação e suíte de testes base.

## Fase 02 — Primeira Experiência Visual & Autenticação
- Telas de Login e Registro conectadas ao `/api/v1/auth`.
- Layout principal responsivo (Sidebar desktop, Sidebar reduzida tablet, Bottom Nav/Drawer mobile).
- Command Palette (`Ctrl/Cmd + K`) e Criação Rápida (`N`).
- Dashboard operacional inicial (Hoje, Atrasadas, Próximas, Em Risco).

## Fase 03 — Núcleo de Projetos e Tarefas
- CRUD completo de Projetos e Tarefas com `organization_id` isolado.
- Checklists, dependências, comentários, etiquetas e responsáveis.
- Quadro Kanban com drag-and-drop e atualização otimista.

## Fase 04 — Calendário, Timeline e Notificações
- Calendário (Mês, Semana, Dia, Agenda mobile-first).
- Timeline cronológica.
- Reminder Engine + Workers assíncronos + WhatsApp (`EvolutionProvider`).

## Fase 05 — Importação, IA & Multi-Tenancy Avançado
- Pipeline de importação (CSV/XLSX/PDF/Texto) com preview editável.
- Assistente contextual via `AIProvider`.
- Gestão avançada de organizações e equipes SaaS.

