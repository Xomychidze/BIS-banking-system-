# Настройка баз данных

Две отдельные базы Postgres, у каждой своя пара ролей:

| Сервис | База | app-роль (приложение, DML) | owner-роль (только миграции) |
|--------|------|----------------------------|------------------------------|
| bank (:8001) | `bank` | `bank_app` | `bank_owner` |
| identity (:8002) | `identity` | `identity_app` | `identity_owner` |

App-роль не может менять схему. Миграции идут под owner-ролью.

## Быстрый старт
```bash
cd api
cp .env.example .env            # задай пароли (change-me...)
docker compose up -d db         # или свой Postgres 14+; тогда пропусти эту строку
pip install -e libs/py-common -r services/bank/requirements.txt
bash scripts/init_db.sh         # базы, роли, права (можно запускать повторно)
bash scripts/migrate.sh         # миграции bank и identity под owner-ролью
cd services/bank && python manage.py runserver 8001
```
`.env` читается автоматически (ищется вверх от папки сервиса), экспортировать переменные не нужно.

## Windows (PowerShell), без WSL
`bash scripts/...` из PowerShell запускает WSL, где нет ни `psql`, ни вашего `.venv`. Используйте PowerShell-скрипты:
```powershell
cd api
copy .env.example .env                      # задай пароли
docker compose up -d db                     # нужен Docker Desktop
powershell -File scripts/init_db.ps1        # psql запускается внутри контейнера
.\.venv\Scripts\Activate.ps1
pip install -e libs/py-common -r services/bank/requirements.txt
powershell -File scripts/migrate.ps1        # миграции под owner-ролью
```
Если не запускаются скрипты: `Set-ExecutionPolicy -Scope Process Bypass`.

## Что создают миграции
- `fx_rates` (bank): курсы, `rate_scaled` целое со scale 1 000 000; в миграции демо-курсы USD/EUR ↔ KZT.
- `audit_log` (обе базы, `py_common.auditlog`): append-only, UPDATE и DELETE запрещены триггером.

## Проверка
```bash
PGPASSWORD=... psql -h localhost -U bank_app -d bank -c "select * from fx_rates"
PGPASSWORD=... psql -h localhost -U bank_app -d bank -c "delete from audit_log"   # должно упасть: append-only
```

## Типичные проблемы
- `permission denied for schema public`: не запускали `init_db.sh`.
- `permission denied` при `migrate`: забыли `DB_MIGRATE_AS_OWNER=1` (используй `scripts/migrate.sh`).
- Windows: используй `.ps1`-скрипты (см. выше), не `bash` из PowerShell.
- Порт 5432 занят локальным Postgres: поменяй `DB_PORT` в `.env`.
