# PULSE — Design System

O Design System do PULSE é centralizado em `frontend/src/styles/tokens.css` e `frontend/src/styles/global.css`.

## Temas

- **Light Mode:** Superfícies claras de alto contraste (`#f6f7f9` canvas, `#ffffff` surface).
- **Dark Mode:** Superfícies obsidian calibradas (`#090b10` canvas, `#11151d` surface).
- Persistência em `localStorage` (`pulse-theme`) com suporte a preferência do sistema (`light` | `dark` | `system`) e script anti-FOUC no `index.html`.

## Tipografia

- **Display:** `Plus Jakarta Sans`
- **UI / Texto:** `Inter`
- **Dados / Datas / Códigos:** `JetBrains Mono`

## Semântica de Estados de Prazo

| Estado | Cor Semântica | Animação |
| :--- | :--- | :--- |
| `NORMAL` | Verde esmeralda | Estática |
| `ATTENTION` | Amarelo | Estática |
| `UPCOMING` | Âmbar | Estática |
| `TOMORROW` | Laranja | Estática |
| `TODAY` | Vermelho | Pulsação moderada (`pulse-animate-today`) |
| `OVERDUE` | Vermelho crítico | Pulsação mais rápida (`pulse-animate-overdue`) |
| `COMPLETED` | Verde positivo | Estática |

> Toda comunicação de estado combina **cor + ícone + texto** e respeita `prefers-reduced-motion: reduce`.

## Breakpoints Responsivos

- `360px` (Mobile S)
- `390px` (Mobile M)
- `430px` (Mobile L)
- `768px` (Tablet)
- `1024px` (Laptop)
- `1280px` (Desktop)
- `1440px` (Wide)
- `1920px` (Ultrawide)

## Fase 04 — Calendário e Central de Notificações

- **Calendário (`/calendar`):** alternância entre `Mês`, `Semana`, `Dia` e `Agenda`, com destaque de tarefas atrasadas em aberto e painel de resumo operacional.
- **Sino de Notificações (`NotificationBell`):** popover no cabeçalho do `AppShell` com contador de não lidas e acesso direto à Central (`/notifications`) e Preferências (`/notifications/preferences`).

