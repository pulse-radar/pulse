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

### 4. Verificação de Build e Tipagem (Frontend)

```bash
cd frontend
npm run typecheck
npm run build
```

