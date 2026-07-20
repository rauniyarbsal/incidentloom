#!/bin/sh
set -eu

compose="docker compose -f compose.yaml -f compose.prod.yaml"

cleanup() {
  $compose down --remove-orphans --volumes >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

$compose up --build -d

attempt=0
until $compose exec -T api python -c \
  "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health/ready')" \
  >/dev/null 2>&1; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 30 ]; then
    $compose ps
    $compose logs --tail=100 api worker frontend
    exit 1
  fi
  sleep 1
done

attempt=0
until $compose exec -T frontend node -e \
  "fetch('http://127.0.0.1:3000/api/health').then(r=>{if(!r.ok)process.exit(1)}).catch(()=>process.exit(1))" \
  >/dev/null 2>&1; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 30 ]; then
    $compose ps
    $compose logs --tail=100 frontend
    exit 1
  fi
  sleep 1
done
$compose ps
echo "Production-like immutable image smoke test passed."
