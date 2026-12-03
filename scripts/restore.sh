#!/usr/bin/env bash
# Восстановление в чистую базу и сверка: ./scripts/restore.sh backups/bank_XXX.dump
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; [ -f .env ] && . ./.env; set +a
FILE="${1:?укажи файл копии}"
SU="${PG_SUPERUSER:-postgres}"; PW="${PG_SUPERPASSWORD:-postgres}"; PORT="${DB_PORT:-5432}"
NEW="bank_restore_$(date +%H%M%S)"

if command -v psql >/dev/null 2>&1; then
  run_psql() { PGPASSWORD="$PW" psql -h localhost -p "$PORT" -U "$SU" -v ON_ERROR_STOP=1 "$@"; }
  run_restore() { PGPASSWORD="$PW" pg_restore -h localhost -p "$PORT" -U "$SU" --no-owner -d "$NEW" < "$FILE"; }
else
  run_psql() { docker compose exec -T -e PGPASSWORD="$PW" db psql -U "$SU" -v ON_ERROR_STOP=1 "$@"; }
  run_restore() { docker compose exec -T -e PGPASSWORD="$PW" db pg_restore -U "$SU" --no-owner -d "$NEW" < "$FILE"; }
fi

run_psql -d postgres -c "CREATE DATABASE $NEW"
run_restore
echo "--- сверка в базе $NEW ---"
run_psql -d "$NEW" -c "SELECT * FROM bank_integrity_report()"
BAD=$(run_psql -d "$NEW" -tA -c "SELECT count(*) FROM bank_integrity_report() WHERE NOT ok")
if [ "$BAD" != "0" ]; then echo "FAIL: расхождений: $BAD"; exit 1; fi
echo "OK: все проверки сверки ok (база $NEW)"