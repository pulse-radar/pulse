# PULSE — Publicação (Supabase + Render + Cloudflare)

Arquitetura gratuita:

```
Navegador ──▶ Cloudflare Worker "pulse" (frontend estático + proxy)
                 └── /api/* → frontend/worker (proxy) — mesmo domínio,
                          │    cookies de login first-party, sem CORS
                          ▼
              Render Web Service "pulse-api" (FastAPI, plano free)
                 ├── PostgreSQL ── Supabase (Session pooler, TLS)
                 ├── Arquivos de importação ── Cloudflare R2 (bucket privado)
                 └── /internal/tick ◀── Cloudflare Workers Cron (a cada minuto)
```

- **Workers do PULSE** (lembretes e importação) rodam dentro do serviço do Render: o *tick* (cron do Cloudflare, a cada minuto) processa lembretes, importações e retenção; após um upload/análise, a importação é processada em segundo plano logo depois da resposta (`IMPORT_INLINE_PROCESSING=true`). Tudo continua idempotente (`FOR UPDATE SKIP LOCKED`).
- O cron também mantém o serviço gratuito do Render acordado (uma instância 24/7 ≈ 720 h, dentro das 750 h/mês gratuitas) e o projeto Supabase ativo.
- O Cloudflare Workers **não executa** o código Python dos workers; ele só agenda a chamada.
- Contas necessárias: **Supabase**, **Render** (login com GitHub) e **Cloudflare** (R2 + Workers).

---

## 1. Supabase (banco)

1. Crie um projeto (região sugerida: **South America (São Paulo)**). Guarde a senha do banco.
2. Em **Connect → Session pooler**, copie a connection string (IPv4):
   `postgresql://postgres.<ref>:<SENHA>@aws-0-sa-east-1.pooler.supabase.com:5432/postgres`
   - Use o **Session pooler (5432)**. Com o *Transaction pooler* (6543), defina também `DB_STATEMENT_CACHE_SIZE=0` no Render.
   - Caracteres especiais na senha precisam ser codificados em URL (ex.: `@` → `%40`).
3. Não crie tabelas: as migrations do Alembic rodam a cada deploy no Render.
4. A migration `0005` ativa RLS sem políticas em todas as tabelas, bloqueando a Data API automática do Supabase (o PULSE não a usa). Opcionalmente desative-a em **Project Settings → Data API**.

## 2. Cloudflare R2 (arquivos)

1. Na conta Cloudflare → **R2** → *Create bucket* `pulse-imports` (sem acesso público, sem domínio r2.dev).
2. **R2 → Manage API tokens → Create API token**: *Object Read & Write*, restrito ao bucket `pulse-imports`.
3. Guarde **Account ID**, **Access Key ID** e **Secret Access Key** (o secret aparece uma única vez).
4. O mesmo bucket guarda os **anexos** (tarefas, comentários, projetos e os enviados pelo WhatsApp) em
   `attachments/{org}/…`. Nada de arquivo vai para o Supabase: lá ficam só nome, tamanho, tipo e hash.
   Limite por arquivo: `ATTACHMENT_MAX_BYTES` (padrão 10 MB). Aceitos: imagens (png, jpg, gif, webp,
   heic), pdf, docx, xlsx, pptx, txt, csv — validados pelo conteúdo; executáveis, scripts, html/svg e
   Office com macro são recusados.

## 3. Render (API)

1. Conta no Render conectada ao GitHub → **New → Blueprint** → `pulse-radar/pulse` (lê `render.yaml`).
2. Preencha as variáveis *sync: false*:

| Variável | Valor |
| :--- | :--- |
| `DATABASE_URL` | connection string do Session pooler do Supabase |
| `CORS_ORIGINS` | `["https://<seu-projeto>.pages.dev"]` (ajuste após o passo 4) |
| `R2_ACCOUNT_ID` / `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` | do passo 2 |

   `SECRET_KEY` e `CRON_SECRET` são gerados pelo Render.
3. Após o deploy: `https://pulse-api.onrender.com/health` → `{"status":"ok"...}`; `/ready` → `database: up` (`redis: down` é esperado).
4. Se a URL do Render for diferente, ajuste `PULSE_API_ORIGIN` em `frontend/wrangler.jsonc` e `PULSE_TICK_URL` em `infra/cloudflare-cron/wrangler.toml`.

## 4. Cloudflare Workers (frontend)

O frontend é publicado como **Worker com arquivos estáticos** (o formato que o painel cria em *Workers & Pages → Create*), configurado por `frontend/wrangler.jsonc`:

- `dist/` é servido como arquivos estáticos, com fallback de SPA para `index.html` (`/tasks`, `/import/...`); cabeçalhos de segurança/cache vêm de `frontend/public/_headers`;
- `/api/*` executa `frontend/worker/index.js`, que encaminha ao Render no mesmo domínio (cookies first-party, sem CORS);
- só as chamadas `/api` contam na cota de requisições do Worker; arquivos estáticos não.

1. **Workers & Pages → Create → Import a repository** → `pulse-radar/pulse`.
2. Nome do Worker: **`pulse`** (igual ao `name` de `frontend/wrangler.jsonc`).
3. Em **Settings → Builds → Build configuration**:

| Campo | Valor |
| :--- | :--- |
| Root directory | `frontend` |
| Build command | `npm run build` |
| Deploy command | `npx wrangler deploy` |
| Production branch | `main` |

4. A URL do Render fica em `PULSE_API_ORIGIN` no `frontend/wrangler.jsonc` (variáveis do painel são sobrescritas pelo arquivo a cada deploy). Não defina `VITE_API_URL`.
5. Depois do deploy, coloque a URL `https://pulse.<subdominio>.workers.dev` em `CORS_ORIGINS` no Render.

> O mesmo frontend também pode ser publicado como projeto **Pages**: `frontend/functions/api/[[path]].js` usa o mesmo proxy.

## 5. Cloudflare Workers (agendador)

```bash
cd infra/cloudflare-cron
npx wrangler login
npx wrangler secret put CRON_SECRET   # cole o CRON_SECRET do Render (aba Environment)
npx wrangler deploy
```

Verifique em **Workers → pulse-cron → Logs** as linhas `tick -> 200` a cada minuto.

## 6. Checklist pós-publicação

- [ ] `/health` e `/ready` do Render respondendo.
- [ ] Cadastro e login pelo domínio `*.workers.dev` (cookies `HttpOnly`/`Secure` no domínio do frontend).
- [ ] Criar tarefa, ver no Kanban e no calendário.
- [ ] Importar um texto e um CSV pequeno; conferir a prévia e confirmar.
- [ ] Logs do `pulse-cron` com `tick -> 200`.

## 7. Vigia, avisos e recursos sem configuração extra

- **Vigia de produção** (`.github/workflows/watchdog.yml`): a cada 20 min confere se a API e o site
  respondem e se os dois estão no último commit de `main` (40 min de tolerância). Se não, a execução
  falha e o **GitHub manda e-mail** — funciona mesmo com o PULSE fora do ar. Rodar na hora:
  *Actions → Vigia de produção → Run workflow*.
- **Aviso de dentro do PULSE:** o tick compara a versão do site com a da API a cada 10 min; se ficarem
  diferentes por 30 min, quem está em `PLATFORM_ADMIN_EMAILS` recebe WhatsApp + e-mail (e outro quando
  normaliza). Na prática: Render → pulse-api → **Manual Deploy → Deploy latest commit**.
- **Erros do app:** erros no navegador e falhas 500 da API ficam em *Configurações → Erros do app*.
- **Notificações no aparelho (Web Push):** as chaves VAPID são geradas sozinhas no primeiro uso e
  guardadas na tabela `system_settings`. Opcional: fixe com `VAPID_PRIVATE_KEY` / `VAPID_PUBLIC_KEY`.
  No iPhone, só funciona com o PULSE instalado na tela de início (iOS 16.4+).
- **Agenda (Google/Outlook/iPhone):** link ICS privado por pessoa em *Meu perfil*; servido em
  `/api/v1/calendar/feed/<segredo>.ics` (o banco guarda só o hash). O Google atualiza a cada poucas horas.
- **Verificação em duas etapas:** código por WhatsApp ou e-mail; se o WhatsApp estiver fora, vai por
  e-mail. Para ninguém ficar trancado, mantenha o e-mail (Brevo) configurado.
- **Exportar:** Excel pela API (`/api/v1/exports/tasks.xlsx`) e PDF pela página de impressão
  (`/print/tasks`).

## Limites do plano gratuito

- **Cloudflare Workers (frontend):** 100 mil requisições/dia no plano free — só chamadas `/api` contam (arquivos estáticos são ilimitados); corpo de requisição até 100 MB, então uploads seguem o limite do PULSE (10 MB).
- **Sem Redis:** o logout limpa os cookies, mas um *access token* já emitido continua válido até expirar (30 min); o rate limit horário de importações fica desativado (o limite de jobs ativos por usuário continua). Para habilitar, crie um Redis (ex.: Render Key Value ou Upstash) e defina `REDIS_URL`.
- Lembretes e importações dependem do cron do Cloudflare; se ele parar, o Render volta a "dormir" após 15 min e o processamento só ocorre em uploads.
- Deploys no plano free levam alguns minutos e reiniciam a instância (sem perda de dados: estado no Supabase e no R2).

## CI (GitHub Actions)

`.github/workflows/ci.yml` roda a cada push e pull request:

- **Backend:** lint de erros graves (`ruff --select E9,F63,F7,F82`) e `pytest`.
- **Frontend:** `npm ci`, `typecheck`, `npm test` (Vitest) e `npm run build`.
- **Workers:** checagem de sintaxe de `frontend/worker/*` e `infra/cloudflare-cron`.

O Render só publica a API depois que esses checks passam (`autoDeployTrigger: checksPass` no `render.yaml`). Confira em **Render → pulse-api → Settings → Build & Deploy → Auto-Deploy**: deve aparecer *After CI Checks Pass*.

> O frontend (Cloudflare Workers Builds) ainda publica a cada push na `main`, sem esperar o CI.

## Backups do banco

`.github/workflows/backup.yml` roda todo dia às 03:00 (horário de Brasília) e também pode ser disparado manualmente em **Actions → Database backup → Run workflow**:

1. `pg_dump` (cliente PostgreSQL 17) do schema `public` do Supabase, formato custom;
2. verificação do arquivo (`pg_restore --list` precisa listar `users` e `alembic_version`);
3. envio para `s3://<R2_BACKUP_BUCKET>/db/pulse-AAAAMMDD-HHMM.dump`;
4. remoção dos backups com mais de 30 dias.

### Configuração (uma vez)

1. Cloudflare → **R2 → Create bucket** `pulse-backups` (privado, sem acesso público).
2. **R2 → Manage API tokens → Create API token** com *Object Read & Write* **somente** no bucket `pulse-backups` (token separado do `pulse-imports`).
3. GitHub → repositório → **Settings → Secrets and variables → Actions → New repository secret**:

| Secret | Valor |
| :--- | :--- |
| `SUPABASE_DB_URL` | a mesma connection string do Session pooler usada no Render |
| `R2_ACCOUNT_ID` | Account ID do Cloudflare |
| `R2_BACKUP_BUCKET` | `pulse-backups` |
| `R2_BACKUP_ACCESS_KEY_ID` | Access Key ID do token do bucket de backups |
| `R2_BACKUP_SECRET_ACCESS_KEY` | Secret Access Key do token do bucket de backups |

4. Rode **Actions → Database backup → Run workflow** e confira o arquivo no bucket.

### Restaurar

O dump contém só o schema `public` (tabelas do PULSE). Restaure sempre primeiro em um banco de teste para conferir:

```bash
# 1. baixar o backup desejado (credenciais do token de backups)
aws s3 cp s3://pulse-backups/db/pulse-AAAAMMDD-HHMM.dump . \
  --endpoint-url https://<ACCOUNT_ID>.r2.cloudflarestorage.com

# 2. conferir o conteúdo
pg_restore --list pulse-AAAAMMDD-HHMM.dump | grep "TABLE DATA"

# 3. restaurar em um banco vazio (PostgreSQL 17+; ignore o aviso "schema public already exists")
pg_restore --no-owner --no-privileges -d "<URL_DO_BANCO_DESTINO>" pulse-AAAAMMDD-HHMM.dump
```

Para voltar a produção a um backup: pause o serviço no Render, restaure no Supabase com `--clean --if-exists` e reative o serviço. Teste validado em 15/11/2026: dump do Supabase restaurado com 27 tabelas, contas, organizações e versão de migration íntegros.

## Lembretes por WhatsApp (gratuito, conexão embutida)

A própria API mantém uma sessão do WhatsApp Web (biblioteca `neonize`/whatsmeow — protocolo
**não oficial**). Não há serviço extra nem custo; a sessão (chaves do aparelho) fica no
PostgreSQL, no schema privado `whatsapp_session`, e sobrevive a reinícios e deploys.

1. No Render, defina `WHATSAPP_PROVIDER=embedded` e `PLATFORM_ADMIN_EMAILS=<seu e-mail de login>`.
2. Entre no PULSE com esse e-mail → **Configurações → WhatsApp da plataforma → Conectar WhatsApp**.
3. No celular do número remetente: WhatsApp → **Aparelhos conectados → Conectar um aparelho** → leia o QR.
4. Cada usuário confirma o próprio número em **Notificações → Preferências → WhatsApp** (código de 6 dígitos).

Segurança e limites:
- Só recebem mensagens números confirmados por código; só vão lembretes de prazo e novas atribuições.
- Envio com intervalo mínimo (`WHATSAPP_MIN_SEND_INTERVAL_SECONDS`, padrão 4 s) e até 5 tentativas;
  com o WhatsApp desconectado a fila espera até 24 h.
- O schema `whatsapp_session` não é acessível pela Data API do Supabase (`anon`/`authenticated`);
  ao conectar, a API ainda ativa RLS em qualquer tabela `whatsmeow_*` criada por engano em `public`.
- Use um chip dedicado: contas que enviam em massa podem ser bloqueadas pelo WhatsApp.

### Grupos e quem recebe o quê

- **Mensagens individuais** (lembretes de prazo e novas atribuições) só vão para **donos e
  administradores** do espaço de trabalho, depois de confirmarem o número.
- **Grupos**: em **Configurações → Grupos do WhatsApp**, um administrador liga um grupo a um
  **time** ou **projeto** colando o link de convite do grupo (o número do PULSE entra sozinho).
  O grupo recebe um **resumo diário** no horário escolhido (padrão: dias úteis): atrasadas,
  vencem hoje e próximos 3 dias. Há também o botão "Enviar resumo agora".

### Criar tarefas mandando mensagem

Donos/administradores com número confirmado podem escrever para o número do PULSE (na conversa
em que receberam o código): _“dia 10/12 reunião às 14h na sala de reunião”_ vira a tarefa
“Reunião na sala de reunião” em 10/12 às 14:00, atribuída a quem mandou, no espaço onde o número
foi confirmado. Entende datas (10/12, 10 de dezembro, hoje, amanhã, sexta, dia 20, em 3 dias),
horários (14h, 14:30, às 3 da tarde, meio-dia) e prioridade (urgente, importante).
Comandos: **hoje**, **desfazer**, **ajuda**. Números desconhecidos são ignorados sem resposta;
limite de 30 mensagens/hora por pessoa; mensagens repetidas não criam tarefas duplicadas.

**Fotos e documentos (📎):** com legenda, a legenda vira a tarefa e o arquivo é anexado; respondendo
em cima de um lembrete, o arquivo vai para a tarefa daquele lembrete; sem legenda e sem resposta, vai
para a tarefa criada pelo WhatsApp nos últimos 30 minutos (senão o PULSE explica como mandar).
Os arquivos passam pela mesma validação dos anexos do app (tipo pelo conteúdo, até 10 MB) e são
guardados no **R2** — o banco guarda só os metadados.
