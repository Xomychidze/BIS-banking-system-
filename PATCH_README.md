# Патч: счета, пополнение, переводы, карты

1. Распакуй архив в корень репозитория (с заменой файлов).
2. Добавь в `.env` две строки:
   IDENTITY_URL=http://127.0.0.1:8002
   KYC_ENFORCEMENT=1
3. `python scripts/dev.py` (применятся миграции bank 0001 и 0002).
4. Клиенту нужен KYC: из `services/identity` выполни
   `python manage.py set_kyc --email EMAIL --status approved`
5. Проверка: `python scripts/smoke_bank.py` (39 проверок), `pytest tests_db` (26, нужен Postgres), `pytest`.
6. Фронт: `npm run gen:api`, дальше подключить страницы счетов, переводов и карт к реальному API.
Логин с любым паролем это моки фронта: открой `http://localhost:4200/?mocks=0`.

## Дополнение: заявки KYC
- Новая таблица `kyc_applications` (миграция identity/kyc 0001, применится при `python scripts/dev.py`).
- Эндпоинты: POST/GET `/api/v1/kyc/applications`, GET `/kyc/applications/mine`, POST `/kyc/applications/{id}/decision`.
- Оператора создаёт `python manage.py create_staff --email op@bank.kz --role operator` (из services/identity).
- Проверка: `python scripts/smoke_kyc.py` (28 проверок).
- Статус KYC в bank кэшируется только для approved, поэтому после одобрения клиент не ждёт.
