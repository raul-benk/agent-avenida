#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="${ROOT_DIR}/backend"

cd "${BACKEND_DIR}"

if [[ ! -f ".env.vps" ]]; then
  echo "Arquivo ${BACKEND_DIR}/.env.vps nao encontrado."
  echo "Copie backend/.env.vps.example para backend/.env.vps e preencha as chaves."
  exit 1
fi

docker compose -f docker-compose.vps.yml --env-file .env.vps up -d --build
docker compose -f docker-compose.vps.yml --env-file .env.vps ps

echo ""
echo "Deploy concluido."
echo "Healthcheck: http://localhost:${PORT:-7621}/health"
