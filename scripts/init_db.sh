#!/usr/bin/env bash
# Создаёт базы и роли для bank и identity. Безопасно запускать повторно.
# Нужен psql и суперпользователь Postgres. Переменные берутся из ../.env (или из окружения).
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f .env ]; then set -a; . ./.env; set +a; fi

export PGHOST="${DB_HOST:-localhost}" PGPORT="${DB_PORT:-5432}"
export PGUSER="${PG_SUPERUSER:-postgres}" PGPASSWORD="${PG_SUPERPASSWORD:-postgres}"

setup_db() {  # имя_бд owner owner_pw app app_pw
  local db="$1" owner="$2" owner_pw="$3" app="$4" app_pw="$5"
  psql -v ON_ERROR_STOP=1 -d postgres \
    -v db="$db" -v owner="$owner" -v owner_pw="$owner_pw" -v app="$app" -v app_pw="$app_pw" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'owner', :'owner_pw')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'owner') \gexec
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'app', :'app_pw')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app') \gexec
SELECT format('ALTER ROLE %I PASSWORD %L', :'owner', :'owner_pw') \gexec
SELECT format('ALTER ROLE %I PASSWORD %L', :'app', :'app_pw') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'db', :'owner')
 WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db') \gexec
SQL
  psql -v ON_ERROR_STOP=1 -d "$db" -v db="$db" -v owner="$owner" -v app="$app" <<'SQL'
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', :'db') \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', :'db', :'app') \gexec
SELECT format('ALTER SCHEMA public OWNER TO %I', :'owner') \gexec
SELECT format('GRANT USAGE ON SCHEMA public TO %I', :'app') \gexec
-- таблицы, которые создаст owner при миграциях, app-роль сможет читать и писать (но не менять схему)
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO %I', :'owner', :'app') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO %I', :'owner', :'app') \gexec
SQL
  echo "OK: $db (owner=$owner, app=$app)"
}

setup_db "${BANK_DB_NAME:-bank}" "${BANK_DB_OWNER_USER:-bank_owner}" "${BANK_DB_OWNER_PASSWORD:?задай BANK_DB_OWNER_PASSWORD}" \
         "${BANK_DB_USER:-bank_app}" "${BANK_DB_PASSWORD:?задай BANK_DB_PASSWORD}"
setup_db "${IDENTITY_DB_NAME:-identity}" "${IDENTITY_DB_OWNER_USER:-identity_owner}" "${IDENTITY_DB_OWNER_PASSWORD:?задай IDENTITY_DB_OWNER_PASSWORD}" \
         "${IDENTITY_DB_USER:-identity_app}" "${IDENTITY_DB_PASSWORD:?задай IDENTITY_DB_PASSWORD}"
