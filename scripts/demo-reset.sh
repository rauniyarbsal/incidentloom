#!/bin/sh
set -eu

environment="${SIGNALOPS_ENVIRONMENT:-development}"
database_url="${DATABASE_URL:-}"

if [ "$environment" = "production" ]; then
  echo "Refusing demo reset: SIGNALOPS_ENVIRONMENT=production." >&2
  exit 1
fi

case "$database_url" in
  ""|*"@postgres:"*|*"localhost"*|*"127.0.0.1"*) ;;
  *)
    echo "Refusing demo reset: DATABASE_URL is not a local Compose database." >&2
    exit 1
    ;;
esac

echo "WARNING: demo-reset destroys local Compose database, Redis, and Qdrant volumes."
docker compose down --remove-orphans --volumes
docker compose up --build -d postgres redis qdrant
docker compose run --rm migrate
docker compose run --rm api python -m signalops.interfaces.seed
docker compose up -d api worker frontend
docker compose run --rm api python -m signalops.interfaces.reindex all
docker compose run --rm api python -m signalops.interfaces.demo_verify
echo "IncidentLoom local demo is ready at http://localhost:${FRONTEND_PORT:-3000}."
