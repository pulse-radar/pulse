# PULSE — Operational Radar

> **"Você coloca o trabalho no PULSE. O PULSE garante que ele não passe batido."**

O **PULSE** é uma plataforma inteligente de gestão de tarefas, prazos, projetos e operações, projetada para atuar como um **radar operacional** para pessoas e equipes, com arquitetura preparada para evolução para SaaS multi-tenant.

## Stack Principal

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy 2 Async, asyncpg, Alembic, Pydantic v2, PostgreSQL 16, Redis 7, PyJWT, Argon2, Pytest.
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS v4, React Router, TanStack Query, Motion, Lucide, React Hook Form, Zod.
- **Infraestrutura:** Docker Compose (PostgreSQL + Redis + Backend + workers de lembretes e de importação), frontend rodando localmente em desenvolvimento.
- **Importação (Fase 05):** openpyxl + defusedxml (XLSX), pypdf (PDF), interpretação local determinística e adaptador opcional de IA (Anthropic) desabilitado por padrão.

## Início Rápido

### 1. Configurar variáveis de ambiente

```bash
cp .env.example .env
```

### 2. Subir infraestrutura e backend via Docker Compose

```bash
docker compose up -d --build
```

A API estará disponível em `http://localhost:8000` (`/health`, `/ready`, `/docs`).

### 3. Rodar o frontend localmente

```bash
cd frontend
npm install
npm run dev
```

O frontend estará disponível em `http://localhost:5173`.

### 4. Rodar testes

```bash
cd backend
.\.venv\Scripts\python.exe -m pytest

cd ../frontend
npm test          # Vitest + Testing Library
npm run typecheck
```

## Importação inteligente de tarefas

Em **Importar tarefas** (menu lateral, botão *Importar* em Tarefas ou atalho no modal *Nova tarefa*) é possível transformar XLSX, CSV, PDF com texto ou texto colado em tarefas. O PULSE analisa em segundo plano (`import-worker`), mostra uma prévia editável com a origem de cada valor e **só cria tarefas após a confirmação**. Detalhes em [Motor de Importação](docs/AI-IMPORT-ENGINE.md).

## Captura automática

Em **Perfil → Captura automática de tarefas**, cada pessoa conecta o Google e escolhe o que vira tarefa sozinho, em tempo real: e-mails com o marcador `PULSE` no Gmail, documentos numa pasta do Drive, "Próximas etapas" das anotações do Google Meet compromissos do Google Agenda (que acompanham remarcações e cancelamentos) e as etapas dos cronogramas IDECAN/IDIB do Repositório IDECAN (um projeto por certame, acompanhando retificações). Reuniões de outras ferramentas (Zoom, Teams, Fireflies, Zapier/Make…) chegam por um link de webhook pessoal. Tudo passa pelo motor de Importação, sem duplicar tarefas, e pode ser criado na hora ou ficar para revisão. Configuração em [Captura automática](docs/AUTO-CAPTURE.md).

## Documentação

- [Arquitetura](docs/ARCHITECTURE.md)
- [Autenticação e Segurança](docs/AUTHENTICATION.md)
- [Auditoria Fase 02](docs/PHASE-02-AUDIT.md)
- [Auditoria Fase 03](docs/PHASE-03-AUDIT.md)
- [Auditoria Fase 04](docs/PHASE-04-AUDIT.md)
- [Auditoria Fase 05](docs/PHASE-05-AUDIT.md)
- [Motor de Importação e IA](docs/AI-IMPORT-ENGINE.md)
- [Captura automática (Gmail, Drive, Meet, Agenda, reuniões)](docs/AUTO-CAPTURE.md)
- [Formatos de Importação](docs/IMPORT-FORMATS.md)
- [Segurança da Importação](docs/IMPORT-SECURITY.md)
- [Retenção da Importação](docs/IMPORT-RETENTION.md)
- [QA Visual Fase 05](docs/PHASE-05-VISUAL-QA.md)
- [Banco de Dados](docs/DATABASE.md)
- [Motor de Prazos](docs/DEADLINE-ENGINE.md)
- [Motor de Notificações](docs/NOTIFICATION-ENGINE.md)
- [Arquitetura WhatsApp](docs/WHATSAPP-ARCHITECTURE.md)
- [Design System](docs/DESIGN-SYSTEM.md)
- [Guia de Desenvolvimento](docs/DEVELOPMENT.md)
- [Publicação (Supabase, Render, Cloudflare)](docs/DEPLOYMENT.md)
- [Roadmap](docs/ROADMAP.md)

