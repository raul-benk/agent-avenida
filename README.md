# Agent ZOI Workspace

## Desenvolvimento local

Rode tudo de uma vez a partir da raiz do projeto:

```bash
npm run dev:all
```

O comando:

- sobe `docker compose up --build` em `backend`
- aguarda a API/container ficarem acessiveis
- aplica `alembic upgrade head`
- inicia o frontend com `npm run dev`

Links esperados:

- frontend: `http://localhost:8080`
- backend: `http://localhost:3232`
- healthcheck: `http://localhost:3232/health`

Pre-requisito:

- arquivo `backend/.env` criado
