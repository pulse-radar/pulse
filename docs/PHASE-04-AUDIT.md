# PULSE — Auditoria Inicial da Fase 04
**Escopo:** Calendário inteligente, motor de prazos, lembretes confiáveis, central de notificações, motor de risco explicável, resumos operacionais e preparação para WhatsApp (Evolution API).

---

## 1. Diagnóstico do Estado Atual

### 1.1 Modelos & Banco de Dados
- **`Task`** (`backend/app/models/task.py`): já possui `due_at` (`DateTime(timezone=True)`), `completed_at`, `status` (`TODO`, `IN_PROGRESS`, `IN_REVIEW`, `BLOCKED`, `DONE`, `CANCELLED`), `priority`, `position`, `version`, `project_id`, `team_id`. **Lacunas:** não possui `start_at` (necessário para eventos com período no calendário) nem `due_has_time` (`bool`, para diferenciar prazos com horário específico de prazos apenas por data).
- **`User` e `Organization`**: ainda não possuem campo `timezone` IANA (ex.: `America/Sao_Paulo`).
- **`TaskReminder` e `NotificationEvent`** (`backend/app/models/notification.py`): criados na migration `0001_initial_foundation`, porém ainda sem integração com serviços, endpoints, preferências, outbox, nem tabela dedicada para inbox de notificações in-app (`notifications`).

### 1.2 Domínio: Prazos & Risco
- **`TaskDeadlineService`** (`backend/app/domain/deadline.py`): centraliza `COMPLETED`, `NO_DUE_DATE`, `OVERDUE`, `TODAY`, `TOMORROW`, `UPCOMING`, `ATTENTION`, `NORMAL`. **Lacuna:** calcula `day_diff` sempre em UTC; se um usuário em `America/Sao_Paulo` (UTC-3) tem uma tarefa às 22:00 local (01:00 UTC do dia seguinte), o cálculo em UTC erra a virada de dia. Precisa aceitar `timezone: str = "UTC"` via `zoneinfo.ZoneInfo`.
- **`TaskRiskService`** (`backend/app/domain/risk.py`): calcula score `0–100` e `RiskLevel` com tags técnicas (`deadline:*`, `unassigned`, etc.). **Lacuna:** faltam justificativas legíveis em português, penalidade progressiva por dias de atraso e sinal de impacto/pressão no projeto.

### 1.3 Workers & Confiabilidade
- **`docker-compose.yml`**: possui `postgres`, `redis` e `backend`, sem container/processo `worker`.
- **Decisão arquitetural:** adotar **PostgreSQL como fonte da verdade** (tabelas `task_reminders`, `outbox_events`, `notifications`, `notification_deliveries`, `notification_preferences`) combinado com **worker assíncrono em Python (`app/workers/reminder_worker.py`)** coordenado por locks no Redis (quando disponível) e `FOR UPDATE SKIP LOCKED` no PostgreSQL. Assim, a queda ou reinício do Redis **nunca** apaga lembretes agendados.

### 1.4 Frontend
- **`AppShell.tsx`**: mantém badges `"Em breve"` em `/calendar`, `/teams` e `/notifications` (remover de `/teams`, `/calendar` e `/notifications`), e não possui ícone de sino com contador de não lidas nem popover da Central de Notificações.
- **`CalendarPage`, `NotificationCenter`, `NotificationPreferencesPage`**: ainda não implementados.

---

## 2. Riscos Identificados & Mitigações

| Risco | Mitigação |
| :--- | :--- |
| Virada de dia / meia-noite em fusos diferentes | Converter timestamps UTC para `ZoneInfo(user_or_org_tz)` no `TaskDeadlineService` e no `ReminderSchedulerService` antes de comparar datas. |
| Lembretes duplicados ou perdidos ao editar/reabrir tarefas | Usar `UniqueConstraint` / `idempotency_key`, cancelar lembretes `PENDING` futuros ao concluir ou mudar `due_at`, preservando histórico `SENT`. |
| Concorrência entre múltiplos workers | `SELECT ... FOR UPDATE SKIP LOCKED` no Postgres + status `PROCESSING` + backoff exponencial e limite de tentativas (`max_attempts=5`). |
| Comparação ingênua naive vs aware | Sempre normalizar com `_ensure_utc()` antes de persistir ou comparar. |

