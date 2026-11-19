# Установка патча (бэкенд: этап А шаги 1-4 + этап Б шаги 5-8)

Распаковать архив **в корень репозитория** с заменой файлов. Своё `.env` архив не трогает.

## Порядок
```
pip install -r requirements-dev.txt          # теперь ставит argon2-cffi и PyJWT
python scripts/gen_jwt_keys.py               # ключи JWT в .env (один раз)
del services\bank\tests\conftest.py          # заменён корневым conftest.py
cd services\identity
python manage.py makemigrations users        # создаёт apps/users/migrations/0001_initial.py
cd ..\..
python scripts/dev.py --reset                # чистые базы: AUTH_USER_MODEL меняется ДО первой миграции users
pytest
python scripts/smoke_auth.py                 # в другом окне, пока dev.py запущен
```
Миграцию `apps/users/migrations/` закоммитьте: без неё у команды identity не поднимется.

## Две строки в openapi.yaml
В `Problem.code` enum добавьте `not_found` и `method_not_allowed` (их теперь отдаёт общий обработчик).
Если там есть тест на enum, он покажет, где ещё поправить. Фронт: `errors.ts`, тексты для этих кодов.

## Что поменялось
- `py_common/problem.py`: единый problem+json, `problem_response`, ValidationError теперь 422 с `errors[]`,
  404 -> `not_found`, 405 -> `method_not_allowed`, непойманное -> 500 `internal_error` (стек в лог).
  Тесты `tests/test_problem.py` обновлены под это (раньше ValidationError был 400, любой 404 `account_not_found`).
- `fx/views.py`: на DRF. Теперь `/fx/*` без токена даёт 401, `correlation_id` в теле == заголовку, отрицательная сумма 422.
- `correlation.py`: входящий `X-Correlation-Id` принимается только вида `[A-Za-z0-9._-]{1,64}` (в audit_log колонка на 64).
- settings: `SECRET_KEY` без запасного значения вне DEBUG, ALLOWED_HOSTS без `*`, X-Frame-Options, JSON-only парсер,
  JWT-аутентификация + IsAuthenticated по умолчанию в обоих сервисах, JSON-логи.
- identity: `User` (AbstractBaseUser, Argon2id), `RefreshToken` (хеш, семья, ротация, обнаружение reuse),
  эндпоинты `/auth/register|login|refresh|logout|me`, аудит в той же транзакции.
