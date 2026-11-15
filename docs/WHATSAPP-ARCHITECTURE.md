# PULSE — Arquitetura de Provedores e Preparação para WhatsApp (Evolution API)

## 1. Abstração de Provedores (`backend/app/providers/notifications.py`)

O domínio de notificações é desacoplado do transporte por meio da interface `NotificationProvider`:
- `InAppNotificationProvider` (**Ativo nesta fase**): persiste notificações na tabela `notifications` com deduplicação por `idempotency_key` e registra entrega em `notification_deliveries`.
- `WhatsAppProvider` (**Preparado para Evolution API**): define o contrato `evolution_api` e estados de entrega (`PENDING`, `PROCESSING`, `SENT`, `DELIVERED`, `FAILED`, `CANCELLED`). Enquanto credenciais da Evolution API não estiverem configuradas, retorna `FAILED` explícito sem simular envio ou entrega.
- `EmailProvider` (**Futuro**): reservado para transporte SMTP/SES.

## 2. Garantias de Entrega

- O PULSE nunca assume entrega ou leitura sem confirmação explícita do provedor externo.
- Toda tentativa de envio gera um registro em `notification_deliveries` com `idempotency_key` para evitar disparos duplicados em reprocessamentos.

