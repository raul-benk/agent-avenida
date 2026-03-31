# Agent ZOI Backend

Backend MVP em Python para o motor de conversa de pre-atendimento.

## Escopo atual

Esta entrega corresponde a `Fase 1 - Fundacao tecnica`:

- FastAPI
- PostgreSQL
- SQLAlchemy 2
- Alembic
- configuracao por ambiente
- healthcheck
- models iniciais

## Como rodar localmente

1. Copie `.env.example` para `.env`.
2. Suba os servicos:

```bash
docker compose up --build
```

3. Aplique a migration inicial:

```bash
docker compose exec api alembic upgrade head
```

4. Verifique a API:

```bash
curl http://localhost:3232/health
curl http://localhost:3232/health/db
```

## Estrutura

```text
app/
  api/
  core/
  models/
  repositories/
  services/
alembic/
prompts/
chunks/
tests/
```
