# PULSE — Guia de Desenvolvimento

## Pré-requisitos

- Python 3.11+
- Node.js 20+ (ou 22+) e npm
- Docker e Docker Compose

## Subindo o Ambiente Completo

### 1. Infraestrutura + Backend (Docker)

```bash
cp .env.example .env
docker compose up -d --build
```

Verificar saúde:
- `GET http://localhost:8000/health`
- `GET http://localhost:8000/ready`

### 2. Backend Local (opcional, para rodar testes e dev rápido)

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
pytest
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Local

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

### 4. Verificação de Build, Tipagem e Testes (Frontend)

```bash
cd frontend
npm run typecheck   # tsc -p tsconfig.app.json (o tsconfig raiz não inclui arquivos)
npm test            # Vitest + Testing Library (jsdom)
npm run build
```

### 5. Workers

```bash
python -m app.workers.reminder_worker   # lembretes
python -m app.workers.import_worker     # importação (necessário para processar uploads/textos)
```

No Docker Compose ambos sobem automaticamente (`worker` e `import-worker`). O `import-worker` compartilha com o `backend` o volume privado `pulse_import_storage`.

> No Windows, o pacote `tzdata` é obrigatório (já em `requirements.txt`) para que `zoneinfo` encontre os fusos IANA.

