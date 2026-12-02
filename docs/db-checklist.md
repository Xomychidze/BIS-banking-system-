# DB checklist
1. Пустая база: DROP DATABASE bank → python scripts/dev.py → OK / FAIL
2. База с демо: python scripts/seed_demo.py → python manage.py migrate → OK / FAIL
3. Повторный migrate: "No migrations to apply" → OK / FAIL
4. Права роли bank_app (запрос ниже): DELETE на deposits, loans, loan_payments, goals, safe_mode_settings отсутствует → OK / FAIL
5. pytest tests_db: N passed
6. Приложение подключается только как bank_app (BANK_DB_USER в .env) → OK / FAIL