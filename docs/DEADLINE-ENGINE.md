# PULSE — Motor Central de Prazos (`TaskDeadlineService`)

## 1. Separação de Conceitos

O PULSE separa estritamente quatro dimensões independentes:
1. **Status de Execução (`TaskStatus`)**: `TODO`, `IN_PROGRESS`, `IN_REVIEW`, `BLOCKED`, `DONE`, `CANCELLED`.
2. **Estado do Prazo (`DeadlineState`)**: `NO_DUE_DATE`, `NORMAL`, `ATTENTION`, `UPCOMING`, `TOMORROW`, `TODAY`, `OVERDUE`, `COMPLETED`.
3. **Prioridade (`TaskPriority`)**: `LOW`, `MEDIUM`, `HIGH`, `URGENT`.
4. **Nível de Risco (`RiskLevel`)**: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL` (score `0–100` calculado pelo `TaskRiskService` com justificativas legíveis).

Uma tarefa pode estar simultaneamente `IN_PROGRESS` e `OVERDUE`, ou `TODO` e `TODAY`.

## 2. Regras de Cálculo e Fusos Horários

Implementação oficial centralizada em `backend/app/domain/deadline.py` (`TaskDeadlineService.evaluate`):
- Todos os timestamps são persistidos em UTC e normalizados via `_ensure_utc()` (nunca há comparação ingênua naive vs aware).
- A avaliação converte `now` e `due_at` para o fuso IANA configurado do usuário (`ZoneInfo(timezone_name)`, padrão `America/Sao_Paulo`) antes de calcular `day_diff = (target_local.date() - current_local.date()).days`.
- **Prazos sem horário (`due_has_time = False`)**: expiram às `23:59:59` do dia local da data de vencimento, evitando falso atraso durante o próprio dia.
- **Tarefas concluídas (`DONE`) ou canceladas (`CANCELLED`)**: retornam `DeadlineState.COMPLETED` e cancelam lembretes futuros.
- **Limiares**:
  - `total_seconds < 0` → `OVERDUE`
  - `day_diff <= 0` → `TODAY`
  - `day_diff == 1` → `TOMORROW`
  - `day_diff <= 3` → `UPCOMING`
  - `day_diff <= 7` → `ATTENTION`
  - `day_diff > 7` → `NORMAL`

