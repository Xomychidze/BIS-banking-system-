#!/usr/bin/env bash
# Резервная копия базы: ./scripts/backup.sh [база]   (по умолчанию bank)
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; [ -f .env ] && . ./.env; set +a
DB="${1:-bank}"
SU="${PG_SUPERUSER:-postgres}"; PW="${PG_SUPERPASSWORD:-postgres}"; PORT="${DB_PORT:-5432}"
mkdir -p backups
OUT="backups/${DB}_$(date +%Y%m%d_%H%M%S).dump"
if command -v pg_dump >/dev/null 2>&1; then
  PGPASSWORD="$PW" pg_dump -h localhost -p "$PORT" -U "$SU" -Fc "$DB" > "$OUT"
else
  docker compose exec -T -e PGPASSWORD="$PW" db pg_dump -U "$SU" -Fc "$DB" > "$OUT"
fi
echo "OK: $OUT"