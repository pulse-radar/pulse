# PULSE — Operational Radar

> **"Você coloca o trabalho no PULSE. O PULSE garante que ele não passe batido."**

O **PULSE** é uma plataforma inteligente de gestão de tarefas, prazos, projetos e operações, projetada para atuar como um **radar operacional** para pessoas e equipes, com arquitetura preparada para evolução para SaaS multi-tenant.

## Stack Principal

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy 2 Async, asyncpg, Alembic, Pydantic v2, PostgreSQL 16, Redis 7, PyJWT, Argon2, Pytest.
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS v4, React Router, TanStack Query, Motion, Lucide, React Hook Form, Zod.
- **Infraestrutura:** Docker Compose (PostgreSQL + Redis + Backend), frontend rodando localmente em desenvolvimento.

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

### 4. Rodar testes do backend

```bash
cd backend
.\.venv\Scripts\python.exe -m pytest
```

## Documentação

- [Arquitetura](docs/ARCHITECTURE.md)
- [Banco de Dados](docs/DATABASE.md)
- [Design System](docs/DESIGN-SYSTEM.md)
- [Guia de Desenvolvimento](docs/DEVELOPMENT.md)
- [Roadmap](docs/ROADMAP.md)

