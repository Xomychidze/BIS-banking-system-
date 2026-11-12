#!/usr/bin/env bash
# Миграции обоих сервисов под owner-ролью.
set -euo pipefail
cd "$(dirname "$0")/.."
export DB_MIGRATE_AS_OWNER=1
for svc in bank identity; do
  (cd "services/$svc" && python manage.py migrate)
done
