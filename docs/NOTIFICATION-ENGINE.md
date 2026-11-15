# PULSE — Motor de Lembretes e Notificações

## 1. Agendamento (`ReminderSchedulerService`)

- Lembretes padrão configuráveis (`offsets_days`): `[7, 5, 3, 1, 0, -1]` (`7D`, `5D`, `3D`, `1D`, `TODAY`, `OVERDUE`).
- Calculados no timezone IANA do destinatário (`NotificationPreference.timezone`) no horário local configurado (`preferred_hour:preferred_minute`), persistidos em UTC na tabela `task_reminders`.
- **Mudança de prazo**: cancela lembretes `PENDING` futuros e agenda o novo cronograma, preservando o histórico de envios `SENT`.
- **Conclusão/cancelamento**: cancela todos os lembretes `PENDING` futuros.
- **Reabertura**: reavalia e reativa lembretes aplicáveis sem duplicar os já enviados.

## 2. Confiabilidade, Idempotência e Recuperação

- **Fonte da verdade**: PostgreSQL (`task_reminders`, `outbox_events`, `notifications`, `notification_deliveries`). A perda ou reinício do Redis nunca apaga lembretes agendados.
- **Worker (`app/workers/reminder_worker.py`)**:
  - Coordena instâncias via lock distribuído no Redis (`pulse:worker:reminders:lock`) com fallback seguro para `SELECT ... FOR UPDATE SKIP LOCKED` no PostgreSQL.
  - Idempotência garantida por `UniqueConstraint("task_id", "rule_code", "scheduled_for")` em `task_reminders` e `idempotency_key` único em `notifications` e `notification_deliveries`.
  - Retentativas com backoff exponencial (`min(60, 2 ** attempts)` minutos) até `max_attempts = 5`, registrando `last_error` e expondo monitoramento em `GET /api/v1/notifications/worker-status` (`OWNER`/`ADMIN`).

