# Agent ZOI Workspace

Workspace do motor de conversa para pre-atendimento automotivo.

## Visao geral

O projeto esta dividido em:

- `backend/`: API FastAPI + PostgreSQL + pipeline de agentes (maestro/comunicador).
- `frontend/`: app React (Vite + TypeScript) para simulacao de conversa.
- `scripts/`: utilitario para subir ambiente completo local (`dev:all`).
- `context/`: documentos de produto, arquitetura e processo.
- `skills.md`: guia de integracao HighLevel com PIT (sem OAuth).

## Arquitetura atual

- Backend:
  - FastAPI (`/health`, `/health/db`, `/api/v1/...`)
  - SQLAlchemy + Alembic
  - Integracao GHL via PIT (`GHL_PIT_TOKEN` + `GHL_LOCATION_ID`)
  - Pipeline de atendimento com estados de conversa e diagnosticos de custo/tokens
- Frontend:
  - React 18 + Vite
  - TanStack Query para sessao e envio de mensagens
  - Proxy de `/api` para backend no modo dev

## Pre-requisitos

- Node.js 20+ e npm
- Docker + Docker Compose
- (Opcional) Python 3.11+ para rodar testes do backend fora de container

## Setup rapido (recomendado)

1. Crie o arquivo de ambiente do backend:

```bash
cp backend/.env.example backend/.env
```

2. Edite `backend/.env` com os campos minimos:

- `DATABASE_URL` com os mesmos dados do `docker-compose.yml`:
  - `postgresql+psycopg://avenida_user:avenida_pass@db:5432/avenida_db`
- `OPENAI_API_KEY` para habilitar respostas da IA
- `GHL_PIT_TOKEN` e `GHL_LOCATION_ID` para integracao com HighLevel

3. Na raiz, suba tudo:

```bash
npm run dev:all
```

Esse comando:

- sobe `docker compose up --build` em `backend`
- aguarda a API/container ficarem prontos
- aplica `alembic upgrade head`
- inicia o frontend com `npm run dev` em `frontend`

## URLs locais

- Frontend: `http://localhost:8080`
- Backend: `http://localhost:3232`
- OpenAPI docs: `http://localhost:3232/docs`
- Health: `http://localhost:3232/health`
- Health DB: `http://localhost:3232/health/db`

## Endpoints principais

### Health

- `GET /health`
- `GET /health/db`

### Chat

- `POST /api/v1/chat/session`
- `POST /api/v1/chat/messages`
- `GET /api/v1/chat/{conversation_id}/messages`
- `GET /api/v1/chat/{conversation_id}/state`

Exemplo de criacao/retomada de sessao:

```bash
curl --request POST \
  --url http://localhost:3232/api/v1/chat/session \
  --header "Content-Type: application/json" \
  --data '{
    "contact": { "name": "Joao", "phone": "+5511999999999" },
    "channel": "webchat"
  }'
```

### Webhook GHL

- `GET /api/v1/webhook/ghl` (verificacao)
- `POST /api/v1/webhook/ghl` (entrada de mensagens)

### Cliente GHL (apoio)

- `GET /api/v1/ghl/contacts/{contact_id}/conversations`

## Desenvolvimento por modulo

### Backend apenas

```bash
cd backend
docker compose up --build
```

### Frontend apenas

```bash
cd frontend
npm install
npm run dev
```

Se necessario, ajuste `VITE_BACKEND_DEV_URL` para apontar para outro backend local.

## Testes

### Backend (fora do container)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

### Frontend

```bash
cd frontend
npm install
npm run test
```

## Deploy VPS (porta 7621)

Este projeto ja possui stack de deploy para VPS em:

- [backend/docker-compose.vps.yml](/Users/raulbehnke/Downloads/agent-avenida-main/backend/docker-compose.vps.yml)
- [backend/.env.vps.example](/Users/raulbehnke/Downloads/agent-avenida-main/backend/.env.vps.example)
- [scripts/deploy-vps.sh](/Users/raulbehnke/Downloads/agent-avenida-main/scripts/deploy-vps.sh)

### 1. Preparar ambiente no servidor

```bash
cd /caminho/do/projeto
cp backend/.env.vps.example backend/.env.vps
```

Edite `backend/.env.vps` e preencha ao menos:

- `OPENAI_API_KEY`
- `GHL_PIT_TOKEN`
- credenciais de banco (`POSTGRES_*`, se quiser customizar)

A porta de publicacao para API no VPS e `7621` (`PORT=7621`).

### 2. Subir stack de producao

```bash
./scripts/deploy-vps.sh
```

Ou manualmente:

```bash
cd backend
docker compose -f docker-compose.vps.yml --env-file .env.vps up -d --build
```

### 3. Validar API no VPS

```bash
curl http://127.0.0.1:7621/health
curl http://127.0.0.1:7621/health/db
```

### 4. Firewall (VPS)

Abra a porta `7621/tcp` no firewall da VPS/provedor.

## DNS do subdominio

Objetivo:

- `avenida.appzoi.com.br` -> `72.60.137.105`

Passos:

1. No painel DNS da zona `appzoi.com.br`, criar registro:
- Tipo: `A`
- Nome/Host: `avenida`
- Valor: `72.60.137.105`
- TTL: `300` (ou automatico)
2. Aguardar propagacao.
3. Validar:

```bash
dig +short avenida.appzoi.com.br
nslookup avenida.appzoi.com.br
```

Resultado esperado: retorno do IP `72.60.137.105`.

Observacao:

- Sem proxy reverso, a URL publica da API fica `http://avenida.appzoi.com.br:7621`.
- Se quiser servir sem porta (443/HTTPS), o proximo passo e configurar Nginx ou Caddy como reverse proxy.

## Troubleshooting rapido

- Erro de conexao com DB:
  - confirme `DATABASE_URL` no `backend/.env` e se o container `db` esta healthy.
- Frontend nao fala com backend:
  - valide `http://localhost:3232/health`
  - confirme proxy do Vite (`/api`) ou ajuste `VITE_API_BASE_URL`.
- API retorna erro da OpenAI:
  - valide `OPENAI_API_KEY` no `backend/.env`.
- Falha em endpoints GHL:
  - valide `GHL_PIT_TOKEN`, `GHL_LOCATION_ID` e escopos do token.
 - Deploy VPS nao sobe:
  - valide `backend/.env.vps`
  - confira `docker compose -f backend/docker-compose.vps.yml --env-file backend/.env.vps logs -f api`

## Seguranca

- Nunca versionar `backend/.env` com segredos reais.
- Nunca versionar `backend/.env.vps` com segredos reais.
- Se uma chave/token for exposta, rotacione imediatamente no provedor.
