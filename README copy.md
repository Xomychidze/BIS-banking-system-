# Bank MVP: каркас

Что здесь есть: контракт `openapi.yaml` v0, два Django-проекта (`identity`, `bank`) с пустыми приложениями и заглушками интерфейсов, `libs/py-common`, пустой фронтенд на Vite.
Чего нет (делает Диас): Docker Compose, Caddy, Postgres-роли, CI, Tailwind/shadcn, MSW, ESLint-правила, сид-данные.

## Запуск бэкенда без Docker (проверка каркаса)
```
python -m venv .venv && source .venv/bin/activate
pip install -e libs/py-common
pip install -r services/bank/requirements.txt
cd services/bank && python manage.py runserver 8001   # GET /health
cd services/identity && python manage.py runserver 8002
```
## Фронтенд
```
cd frontend && npm install
npm run gen:api     # генерирует типы из ../openapi.yaml
npm run dev
```
## Порты и маршрутизация (для Caddy)
- `/api/v1/auth, kyc, users, audit` -> identity (:8002)
- `/api/v1/accounts, transfers, cards, deposits, loans, clock` -> bank (:8001)
- `/internal/*` наружу не публикуется

## Заглушки интерфейсов (контракты между людьми)
- `services/bank/apps/core/services/public.py` для Алины (lending)
- `services/bank/apps/fraud/decision.py` для Алибека (`FraudContext`, `Decision`, `evaluate`)
- `services/bank/apps/fx/convert.py` для Алибека
- `libs/py-common/py_common/money.py` для Алины (заглушка, она заменяет)

## Проверка границ модулей
`cd services/bank && lint-imports` (конфиг `.importlinter`)
