# PULSE — Publicação (Supabase + Render + Cloudflare)

Arquitetura gratuita:

```
Navegador ──▶ Cloudflare Pages (frontend estático)
                 └── /api/* → Pages Function (frontend/functions/api) — mesmo domínio,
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
- Contas necessárias: **Supabase**, **Render** (login com GitHub) e **Cloudflare** (R2 + Pages + Workers).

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

## 3. Render (API)

1. Conta no Render conectada ao GitHub → **New → Blueprint** → `vhugo4321/pulse` (lê `render.yaml`).
2. Preencha as variáveis *sync: false*:

| Variável | Valor |
| :--- | :--- |
| `DATABASE_URL` | connection string do Session pooler do Supabase |
| `CORS_ORIGINS` | `["https://<seu-projeto>.pages.dev"]` (ajuste após o passo 4) |
| `R2_ACCOUNT_ID` / `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` | do passo 2 |

   `SECRET_KEY` e `CRON_SECRET` são gerados pelo Render.
3. Após o deploy: `https://pulse-api.onrender.com/health` → `{"status":"ok"...}`; `/ready` → `database: up` (`redis: down` é esperado).
4. Se a URL do Render for diferente, ajuste `PULSE_API_ORIGIN` (passo 4) e `PULSE_TICK_URL` em `infra/cloudflare-cron/wrangler.toml`.

## 4. Cloudflare Pages (frontend)

1. **Workers & Pages → Create → Pages → Connect to Git** → `vhugo4321/pulse`.
2. Configuração de build:

| Campo | Valor |
| :--- | :--- |
| Framework preset | Vite (ou *None*) |
| Root directory | `frontend` |
| Build command | `npm run build` |
| Build output directory | `dist` |
| Variável de ambiente | `PULSE_API_ORIGIN = https://pulse-api.onrender.com` |

   Não defina `VITE_API_URL`: em produção o frontend usa o mesmo domínio, e a Function `frontend/functions/api/[[path]].js` encaminha `/api/*` ao Render.
3. Depois do deploy, coloque a URL `https://<projeto>.pages.dev` em `CORS_ORIGINS` no Render.
4. Rotas da SPA (`/tasks`, `/import/...`) funcionam sem configuração: sem `404.html`, o Pages serve `index.html`. Cabeçalhos de segurança/cache vêm de `frontend/public/_headers`.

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
- [ ] Cadastro e login pelo domínio `*.pages.dev` (cookies `HttpOnly`/`Secure` no domínio do Pages).
- [ ] Criar tarefa, ver no Kanban e no calendário.
- [ ] Importar um texto e um CSV pequeno; conferir a prévia e confirmar.
- [ ] Logs do `pulse-cron` com `tick -> 200`.

## Limites do plano gratuito

- **Cloudflare Pages Functions:** 100 mil requisições/dia (cada chamada `/api` conta); corpo de requisição até 100 MB — uploads seguem o limite do PULSE (10 MB).
- **Sem Redis:** o logout limpa os cookies, mas um *access token* já emitido continua válido até expirar (30 min); o rate limit horário de importações fica desativado (o limite de jobs ativos por usuário continua). Para habilitar, crie um Redis (ex.: Render Key Value ou Upstash) e defina `REDIS_URL`.
- Lembretes e importações dependem do cron do Cloudflare; se ele parar, o Render volta a "dormir" após 15 min e o processamento só ocorre em uploads.
- Deploys no plano free levam alguns minutos e reiniciam a instância (sem perda de dados: estado no Supabase e no R2).
