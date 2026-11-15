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
│   │   ├── providers/    # Abstrações de entrega (InApp, WhatsApp stub, Email stub)
│   │   ├── workers/      # Workers assíncronos: lembretes e importação (PostgreSQL SKIP LOCKED)
│   │   └── integrations/ # Integrações externas (Evolution API, AIProvider/Anthropic, StorageProvider local privado)
│   ├── alembic/          # Migrações de banco de dados
│   └── tests/            # Suíte Pytest
└── frontend/
    └── src/
        ├── styles/       # Design Tokens (tokens.css) e estilos globais
        ├── shared/       # UI primitives, tema, HTTP client, breakpoints
        ├── features/     # Módulos por domínio (auth, tasks, projects, health)
        └── pages/        # Páginas da aplicação
```


## Importação Inteligente (Fase 05)

```
API /api/v1/imports  ──(valida + armazena)──▶ StorageProvider (privado)
        │                                        │
        ▼                                        ▼
   import_jobs ◀──── import-worker (claim SKIP LOCKED) ── Extractors (XLSX/CSV/PDF/Texto)
        │                         ├── Interpretação: HeuristicTextInterpreter | LLMTextInterpreter(AIProvider)
        │                         ├── EvidenceGuard (não invenção) + parser de datas (domain/import_dates.py)
        │                         └── Resolver (membros/projetos/etiquetas da organização, duplicidades)
        ▼
   import_items (prévia editável) ──confirmação idempotente──▶ TaskService.create_task
                                                              ├── ReminderSchedulerService (lembretes)
                                                              ├── NotificationService (atribuição)
                                                              └── ActivityLog (auditoria)
```

- Nenhuma extração ou chamada de IA ocorre dentro da requisição HTTP; a API apenas valida, armazena e consulta o estado.
- A confirmação é a única etapa que cria tarefas: cada item em um *savepoint* próprio (falha parcial reportada item a item), dependências em segunda passagem.
- Conversão de datas da prévia para o instante persistido: `TaskDeadlineService.to_storage_utc` (motor de prazos único).
- Escritas da importação fazem `commit` antes da resposta, pois o cliente consulta o estado logo em seguida (o `get_db_session` só confirma no teardown, depois do envio da resposta).
