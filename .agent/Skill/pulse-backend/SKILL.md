# PULSE — BACKEND ENGINEERING SKILL

## 1. STACK

Backend principal:

- Python 3.x
- FastAPI
- Pydantic v2
- SQLAlchemy 2.x Async
- asyncpg
- Alembic
- PostgreSQL
- Redis
- JWT
- Argon2
- httpx

Arquitetura preparada para workers assíncronos.

---

# 2. ARQUITETURA

Utilizar separação clara:

API
→ Application Services
→ Domain
→ Repository
→ Database

Integrações externas devem ficar isoladas.

Estrutura recomendada:

backend/
├── app/
│   ├── api/
│   ├── core/
│   ├── domain/
│   ├── models/
│   ├── schemas/
│   ├── repositories/
│   ├── services/
│   ├── workers/
│   ├── integrations/
│   └── main.py
│
├── alembic/
└── tests/

---

# 3. DOMÍNIOS

Separar os principais domínios:

auth
users
organizations
teams
projects
tasks
checklists
dependencies
comments
attachments
notifications
whatsapp
imports
ai
analytics
audit

---

# 4. BANCO DE DADOS

Entidades principais:

users
organizations
memberships
teams
team_members

projects
project_members

tasks
task_assignees
task_checklists
task_dependencies
task_comments
task_attachments
task_labels

task_reminders
notification_events

whatsapp_connections
whatsapp_contacts
whatsapp_groups

imports
import_items

ai_sessions

activity_logs

---

# 5. MULTI-TENANCY

Todas as entidades pertencentes à organização devem possuir relacionamento seguro com organization_id.

Nunca confiar no organization_id enviado pelo frontend.

A organização deve ser determinada pelo contexto autenticado.

Toda consulta deve respeitar o tenant atual.

---

# 6. AUTORIZAÇÃO

Autenticação e autorização são responsabilidades diferentes.

Autenticação:

"Quem é você?"

Autorização:

"O que você pode fazer?"

Permissões devem ser verificadas no backend.

Nunca confiar apenas em esconder botões no frontend.

---

# 7. TAREFAS

Task deve possuir:

id
organization_id
project_id
title
description
status
priority
due_at
created_by
created_at
updated_at
completed_at

Campos adicionais podem ser adicionados conforme necessidade.

---

# 8. STATUS

Status não deve ser confundido com prazo.

Exemplo:

Status:
IN_PROGRESS

Prazo:
OVERDUE

Uma tarefa pode estar:

EM ANDAMENTO + ATRASADA.

---

# 9. PRIORIDADE

Definir:

LOW
MEDIUM
HIGH
URGENT

Prioridade é diferente de risco.

---

# 10. DEADLINE ENGINE

Criar serviço dedicado para calcular estado temporal.

Exemplo conceitual:

TaskDeadlineService

Responsabilidades:

- verificar prazo;
- determinar estado;
- calcular tempo restante;
- calcular atraso;
- gerar eventos necessários.

Nunca espalhar regras de prazo em vários endpoints.

---

# 11. REMINDER ENGINE

Criar motor de lembretes.

Entrada:

due_at

Saída:

reminder events.

Exemplo:

7D
5D
3D
1D
TODAY
OVERDUE

Os eventos devem ser idempotentes.

Nunca enviar duas vezes o mesmo lembrete por erro de processamento.

---

# 12. WORKERS

Processamentos assíncronos:

- lembretes;
- WhatsApp;
- importações;
- análise IA;
- processamento de arquivos;
- tarefas recorrentes.

Não executar trabalhos pesados dentro do request HTTP.

---

# 13. REDIS

Usar Redis para:

- filas;
- locks;
- cache;
- rate limiting;
- controle de jobs;
- deduplicação.

Nunca utilizar Redis como fonte principal dos dados das tarefas.

PostgreSQL é a fonte de verdade.

---

# 14. WHATSAPP

Criar interface:

WhatsAppProvider

Métodos conceituais:

send_message()
send_template()
send_media()
send_to_contact()
send_to_group()

Implementação inicial:

EvolutionProvider

Implementação futura:

MetaCloudProvider

Nenhum serviço de domínio deve conhecer detalhes da Evolution API.

---

# 15. NOTIFICATION SERVICE

Fluxo:

Task
→ ReminderEngine
→ NotificationService
→ Provider
→ WhatsApp

O NotificationService deve registrar:

- destinatário;
- conteúdo;
- provider;
- status;
- tentativa;
- erro;
- timestamp.

---

# 16. IDEMPOTÊNCIA

Operações críticas devem ser idempotentes.

Principalmente:

- criação de lembretes;
- envio de WhatsApp;
- importações;
- processamento de jobs.

---

# 17. IMPORTAÇÃO

Importação deve ser pipeline:

Upload
→ validação
→ parsing
→ normalização
→ interpretação
→ preview
→ confirmação
→ persistência.

A importação não deve criar tarefas sem confirmação quando houver dados ambíguos.

---

# 18. IA

Criar camada:

AIProvider

Nunca espalhar chamadas de IA pelo código.

O serviço de IA deve receber contexto estruturado e retornar dados estruturados.

Quando possível, usar schemas Pydantic para validar respostas da IA.

---

# 19. ARQUIVOS

Arquivos não devem ser armazenados diretamente no PostgreSQL.

Utilizar storage compatível com objetos.

Criar abstração:

StorageProvider

Preparar para:

- S3;
- Cloudflare R2;
- outros providers.

---

# 20. AUDITORIA

Registrar eventos importantes:

- criação;
- alteração;
- conclusão;
- exclusão;
- mudança de responsável;
- mudança de prazo;
- alteração de prioridade;
- envio de notificação;
- integração.

Não registrar secrets ou informações sensíveis desnecessárias.

---

# 21. API

Usar versionamento:

/api/v1/

Organizar endpoints por domínio.

Exemplo:

/api/v1/projects
/api/v1/tasks
/api/v1/teams
/api/v1/notifications

---

# 22. ERROS

Nunca retornar stack trace para o usuário.

Erros devem possuir estrutura consistente.

Exemplo:

{
  "code": "TASK_NOT_FOUND",
  "message": "Task not found"
}

Mensagens internas não devem vazar detalhes de infraestrutura.

---

# 23. TESTES

Obrigatório possuir testes para:

- autenticação;
- autorização;
- CRUD;
- multi-tenancy;
- prazos;
- lembretes;
- idempotência;
- importação;
- WhatsApp;
- permissões;
- dependências.

Testar principalmente regras de negócio.

---

# 24. MIGRATIONS

Toda alteração estrutural deve passar por Alembic.

Nunca modificar produção manualmente.

Migration deve possuir:

- upgrade;
- downgrade;
- nomes claros;
- dependências corretas.

---

# 25. OBSERVABILIDADE

Registrar:

- erros;
- jobs;
- notificações;
- integrações;
- duração de operações críticas.

Preparar health checks:

/health
/ready

---

# 26. REGRA DE OURO

O backend deve continuar funcionando corretamente mesmo que:

- frontend falhe;
- Redis fique indisponível;
- WhatsApp fique indisponível;
- IA esteja indisponível.

Integrações externas não podem destruir o núcleo do sistema.