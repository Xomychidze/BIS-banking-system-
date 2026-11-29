# Bank MVP

Демо-банк (без реальных денег). Контракт API: `openapi.yaml`. Два Django-сервиса (`identity`, `bank`), общая библиотека `libs/py-common`, фронтенд на Angular (`frontend-ng`, пока работает на MSW-моках).

## Статус
- Готово: контракт v0 (+ `/fx/*`), Postgres-схема и скрипты (`fx_rates`, `audit_log`), `py_common` (money, problem, correlation, audit, env), логика lending/fraud/fx как чистые функции с тестами, фронт: вход, регистрация, back-office KYC на моках.
- В работе: конвертация валют и `/fx/*` (Алина), логирование (Диас), главная и регистрация на фронте (Аяна), очередь KYC и клиенты (Алибек).
- Ещё нет: view и модели для accounts/transfers/cards/deposits/loans, JWT-аутентификация в сервисах, Caddy, CI.

## Запуск бэкенда
Нужен Python 3.11+ и Docker Desktop (или свой Postgres 14+). Подробности: [docs/db-setup.md](docs/db-setup.md).
```
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python scripts/gen_jwt_keys.py        # ключи JWT в .env (один раз)
python scripts/dev.py                 # .env, Postgres в Docker, роли, миграции, оба сервиса (:8001, :8002)
```
Флаги `dev.py`: `--front` (ещё и фронтенд на :4200), `--no-docker` (свой Postgres), `--no-run` (только БД и миграции), `--reset` (стереть данные БД).

## Тесты
```
pytest                 # tests/ и services/bank/tests, без БД
pytest tests_db        # нужен Postgres
```
Проверка границ модулей: `cd services/bank && lint-imports` (конфиг `.importlinter`).

## Фронтенд
```
cd frontend-ng && npm install
npm run gen:api     # типы из ../openapi.yaml -> src/app/core/api/schema.d.ts
npm start           # http://localhost:4200
npm test            # Vitest
```
Обработчики моков в `src/mocks/handlers.ts`. Прокси `/api/v1` на :8001 и :8002 настроен в `proxy.conf.json`. Реальный бэкенд: `http://localhost:4200/?mocks=0`, моки: `?mocks=1`.

## Порты и маршрутизация (для Caddy)
- `/api/v1/auth, kyc, users, audit` -> identity (:8002)
- `/api/v1/accounts, transfers, cards, deposits, loans, fx, clock` -> bank (:8001)
- `/internal/*` наружу не публикуется

## Базы данных
Две отдельные базы, у каждой своя app-роль (DML) и owner-роль (только миграции).
- `fx_rates` (bank): курсы, `rate_scaled` целое со scale 1 000 000. В миграции демо-курсы USD/EUR <-> KZT.
- `audit_log` (обе базы, `py_common.auditlog`): append-only, запись через `py_common.audit.write_audit(actor, action, object, details)` внутри транзакции операции.

## Интерфейсы между людьми
- `services/bank/apps/core/services/public.py`: для lending (Алина)
- `services/bank/apps/fraud/decision.py`: для fraud (`FraudContext`, `Decision`, `evaluate`)
- `services/bank/apps/fx/convert.py` и `models.py`: конвертация и курсы (Алина)
- `libs/py-common/py_common/money.py`: деньги как целые minor units, без float
- `libs/py-common/py_common/audit.py`: журнал действий

## Команда
См. `team.md`. Распределение задач по людям ведётся отдельно.

## Деплой (один сервер, Docker)

```
cp deploy/prod.env.example .env.prod      # заполнить, в git не коммитить
docker compose -f deploy/docker-compose.prod.yml --env-file .env.prod up -d --build
```
Caddy отдаёт фронт и проксирует `/api/v1/*` (identity: auth/kyc/users/audit/backoffice/clients; остальное — bank), `/internal/*` закрыт. `SITE_ADDRESS=bank.example.com` включает авто-HTTPS. Сервисы — gunicorn; роли БД и миграции делает одноразовый сервис `init`.
