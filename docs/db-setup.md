# Настройка баз данных

Две отдельные базы Postgres, у каждой своя пара ролей:

| Сервис | База | app-роль (приложение, DML) | owner-роль (только миграции) |
|--------|------|----------------------------|------------------------------|
| bank (:8001) | `bank` | `bank_app` | `bank_owner` |
| identity (:8002) | `identity` | `identity_app` | `identity_owner` |

App-роль не может менять схему. Миграции идут под owner-ролью.

## Быстрый старт
```
pip install -r requirements-dev.txt
python scripts/dev.py              # Postgres в Docker, роли, базы, права, миграции, оба сервиса
python scripts/dev.py --no-docker  # если Postgres уже стоит (параметры в .env)
python scripts/dev.py --reset      # стереть данные БД и начать заново
```
Работает одинаково на Windows, Linux и macOS: `psql`, `bash` и WSL не нужны. Повторный запуск безопасен.
`.env` создаётся из `.env.example` при первом запуске и читается автоматически (ищется вверх от папки сервиса).

## Что создают миграции
- `fx_rates` (bank): курсы, `rate_scaled` целое со scale 1 000 000; в миграции демо-курсы USD/EUR ↔ KZT.
- `audit_log` (обе базы, `py_common.auditlog`): append-only, UPDATE и DELETE запрещены триггером.

## Проверка
```bash
PGPASSWORD=... psql -h localhost -U bank_app -d bank -c "select * from fx_rates"
PGPASSWORD=... psql -h localhost -U bank_app -d bank -c "delete from audit_log"   # должно упасть: append-only
```

## Типичные проблемы
- `permission denied for schema public` или при `migrate`: базы и роли создавались не через `python scripts/dev.py`, запустите его (повторный запуск безопасен).
- Порт 5432 занят локальным Postgres: поменяй `DB_PORT` в `.env`.
