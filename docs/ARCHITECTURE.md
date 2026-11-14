# PULSE — Arquitetura do Sistema

## Visão Geral

O PULSE segue uma arquitetura modular em camadas no backend e orientada a funcionalidades (*feature-based*) no frontend, garantindo desacoplamento entre regras de negócio, infraestrutura e integrações externas.

```
API (FastAPI Routers / Deps)
  → Application Services
    → Domain (Deadline Engine, Risk Engine, Enums)
      → Repositories (Tenant-Scoped Async SQLAlchemy)
        → PostgreSQL (Fonte de Verdade)
```

## Multi-Tenancy

- Toda entidade de negócio pertence a uma `Organization` via `organization_id`.
- O `organization_id` nunca é aceito do cliente sem validação: ele é extraído do contexto autenticado (`AuthContext`) e validado contra a tabela `memberships`.
- `TenantRepository` impõe filtragem por `organization_id` em todas as consultas.

## Resiliência (Regra de Ouro)

- **PostgreSQL** é a única fonte de verdade dos dados principais.
- **Redis** é usado para cache, filas, locks, rate limiting e deduplicação. Se o Redis ficar indisponível, `/ready` reporta `degraded` (`redis: down`), mas o núcleo da API continua operando.
- **Integrações externas** (`WhatsAppProvider`, `AIProvider`, `StorageProvider`) ficam isoladas em `backend/app/integrations/` atrás de interfaces abstratas.

## Estrutura de Diretórios

```
PULSE/
├── backend/
│   ├── app/
│   │   ├── api/          # Rotas versionadas (/api/v1) e dependências
│   │   ├── core/         # Config, DB, Redis, JWT/Argon2, Exceptions, Logging
│   │   ├── domain/       # Regras puras (TaskDeadlineService, TaskRiskService)
│   │   ├── models/       # Modelos SQLAlchemy 2 Async
│   │   ├── schemas/      # Schemas Pydantic v2
│   │   ├── repositories/ # Acesso a dados com isolamento por tenant
│   │   ├── services/     # Casos de uso da aplicação
│   │   ├── workers/      # Base de workers assíncronos idempotentes
│   │   └── integrations/ # WhatsApp (Evolution), AI, Storage (S3/R2)
│   ├── alembic/          # Migrações de banco de dados
│   └── tests/            # Suíte Pytest
└── frontend/
    └── src/
        ├── styles/       # Design Tokens (tokens.css) e estilos globais
        ├── shared/       # UI primitives, tema, HTTP client, breakpoints
        ├── features/     # Módulos por domínio (auth, tasks, projects, health)
        └── pages/        # Páginas da aplicação
```

