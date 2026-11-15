# PULSE — Publicação (Supabase + Render + Cloudflare + Vercel)

Arquitetura gratuita:

```
Navegador ──▶ Vercel (frontend estático)
                 └── /api/* (proxy, mesmo domínio → cookies first-party)
                          ▼
              Render Web Service "pulse-api" (FastAPI, plano free)
                 ├── PostgreSQL ── Supabase (Session pooler, TLS)
                 ├── Arquivos de importação ── Cloudflare R2 (bucket privado)
                 └── /internal/tick ◀── Cloudflare Workers Cron (a cada minuto)
```

- **Workers do PULSE** (lembretes e importação) rodam dentro do serviço do Render: o *tick* (cron do Cloudflare, a cada minuto) processa lembretes, importações e retenção; após um upload/análise, a importação é processada em segundo plano logo depois da resposta (`IMPORT_INLINE_PROCESSING=true`). Tudo continua idempotente (`FOR UPDATE SKIP LOCKED`).
- O cron também mantém o serviço gratuito do Render acordado (uma instância 24/7 ≈ 720 h, dentro das 750 h/mês gratuitas) e o projeto Supabase ativo.
- O Cloudflare Workers **não executa** o código Python dos workers; ele só agenda a chamada.

---

## 1. Supabase (banco)

1. Crie um projeto (região sugerida: **South America (São Paulo)**). Guarde a senha do banco.
2. Em **Connect → Session pooler**, copie a connection string (IPv4), no formato:
   `postgresql://postgres.<ref>:<SENHA>@aws-0-sa-east-1.pooler.supabase.com:5432/postgres`
   - Use o **Session pooler (porta 5432)**. Se usar o *Transaction pooler* (6543), defina também `DB_STATEMENT_CACHE_SIZE=0` no Render.
   - Caracteres especiais na senha precisam ser codificados em URL (ex.: `@` → `%40`).
3. Não é preciso criar tabelas: as migrations do Alembic rodam a cada deploy no Render.
4. A migration `0005` ativa RLS sem políticas em todas as tabelas: a Data API automática do Supabase não consegue ler os dados do PULSE. Opcionalmente, desative a Data API em **Project Settings → Data API**, já que o PULSE não a usa.

## 2. Cloudflare R2 (arquivos)

1. Crie uma conta Cloudflare → **R2** → *Create bucket* `pulse-imports` (sem acesso público, sem domínio r2.dev).
2. **R2 → Manage API tokens → Create API token**: permissão *Object Read & Write*, restrita ao bucket `pulse-imports`.
3. Guarde **Account ID**, **Access Key ID** e **Secret Access Key** (o secret só aparece uma vez).

## 3. Render (API)

1. Crie uma conta no Render conectada ao GitHub.
2. **New → Blueprint** → repositório `vhugo4321/pulse` → o Render lê `render.yaml` e cria o serviço `pulse-api`.
3. Preencha as variáveis marcadas como *sync: false*:

| Variável | Valor |
| :--- | :--- |
| `DATABASE_URL` | connection string do Session pooler do Supabase |
| `CORS_ORIGINS` | `["https://<seu-projeto>.vercel.app"]` (ajuste após o passo 4) |
| `R2_ACCOUNT_ID` / `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` | do passo 2 |

   `SECRET_KEY` e `CRON_SECRET` são gerados automaticamente pelo Render.
4. Após o deploy, confira `https://pulse-api.onrender.com/health` (deve responder `{"status":"ok",...}`) e `/ready` (`database: up`; `redis: down` é esperado, pois o Redis está desativado).
5. Se o Render atribuir outra URL (nome já usado), ajuste a URL em `frontend/vercel.json` e `infra/cloudflare-cron/wrangler.toml`.

## 4. Vercel (frontend)

1. **Add New → Project** → importe `vhugo4321/pulse`.
2. **Root Directory:** `frontend` (o restante vem de `frontend/vercel.json`). Não defina `VITE_API_URL`: em produção o frontend usa o mesmo domínio e a Vercel encaminha `/api/*` para o Render.
3. Depois do deploy, coloque a URL final em `CORS_ORIGINS` no Render.

## 5. Cloudflare Workers (agendador)

```bash
cd infra/cloudflare-cron
npx wrangler login
npx wrangler secret put CRON_SECRET   # cole o CRON_SECRET do Render (Environment)
npx wrangler deploy
```

Verifique em **Workers → pulse-cron → Logs** as linhas `tick -> 200` a cada minuto.

## 6. Checklist pós-publicação

- [ ] `/health` e `/ready` do Render respondendo.
- [ ] Cadastro e login pelo domínio da Vercel (cookies `HttpOnly`/`Secure` no domínio da Vercel).
- [ ] Criar tarefa, ver no Kanban e no calendário.
- [ ] Importar um texto e um CSV pequeno; conferir a prévia e confirmar.
- [ ] Logs do `pulse-cron` com `tick -> 200`.

## Limitações conhecidas do plano gratuito

- **Uploads ≤ 4 MB** em produção (`IMPORT_MAX_FILE_BYTES=4194304`), pois passam pelo proxy da Vercel.
- **Sem Redis:** o logout limpa os cookies, mas um *access token* já emitido continua válido até expirar (30 min); o rate limit por hora de importações fica desativado (o limite de jobs ativos por usuário continua). Para habilitar, crie um Redis (ex.: Render Key Value ou Upstash) e defina `REDIS_URL`.
- Lembretes e importações dependem do cron do Cloudflare; se ele parar, o serviço do Render volta a "dormir" após 15 min e o processamento só ocorre em uploads.
- Deploys no plano free levam alguns minutos e reiniciam a instância (sem perda de dados: estado no Supabase e no R2).
