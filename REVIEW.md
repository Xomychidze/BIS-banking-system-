# Разбор архивов (18 ноября): что не так и как ускорить запуск

Проверял запуском: Postgres 16, Python 3.13, чистая база. Docker в моей среде не работает, поэтому цепочку с `docker compose` я не мерил, всё остальное прогнал.

## Что работает (хорошо)
- Роли owner/app, права по умолчанию, триггер append-only на `audit_log`: `delete` под app-ролью падает, `create table` падает, `select` из `fx_rates` работает.
- `init_db` повторно запускать безопасно.
- Логика: 84 теста (`tests` + `services/bank/tests`) и 89 (`all_tests`) проходят.
- `/health` отвечает у обоих сервисов.

## Что не так (по важности)

| № | Проблема | Чем грозит | Исправление |
|---|---|---|---|
| 1 | Во всех `.sh`, `.sql`, `.env`, `.yml`, `.py` окончания строк **CRLF** | На WSL/Linux/Mac `bash scripts/init_db.sh` падает: `set: pipefail: invalid option name`. В `.env` пароли получают невидимый `\r` | `.gitattributes` (`* text=auto eol=lf`), затем `git add --renormalize .` |
| 2 | `README.md` сохранён в **UTF-16** | GitHub показывает мусор, диффы ломаются | Пересохранить в UTF-8 |
| 3 | Команда из README `pytest tests services/bank/tests` падает: `No module named 'apps'` | Новичок видит красное в первый же день | `pytest.ini` с `pythonpath` (в архиве правок) |
| 4 | Запуск = 6 шагов, два набора скриптов (`.sh` и `.ps1`), `.ps1` ещё и ходит в docker | Каждый шаг ломается по-своему на Windows/WSL | `python scripts/dev.py`: одна команда для всего |
| 5 | Зависимости в двух файлах с разными путями: `-e ./libs/py-common` (bank) и `-e ../../libs/py-common` (identity). README ставит только bank | Один из путей всегда неверен, зависит от папки запуска | Один `requirements.txt` в корне, ещё `requirements-dev.txt` для тестов |
| 6 | `all_tests/` дублирует `tests/` и `services/bank/tests/`, тестам нужны `jsonschema`, `openapi-spec-validator`, `pyyaml`, которых нет ни в одном requirements | Две версии одних тестов, зелёные только у того, кто доставил пакеты вручную | Оставить одно место для тестов, зависимости в `requirements-dev.txt` |
| 7 | `openapi.yaml` описывает `/fx/rates` и `/fx/convert`, а в `config/urls.py` только `/health` | Контракт обещает то, чего нет. Тесты контракта проверяют только валидность схемы, не наличие эндпоинтов | Либо реализовать (А3 Алины), либо пометить в OpenAPI как «ещё не реализовано» |
| 8 | В архиве лежит `.env` и `*.egg-info` (в `.gitignore` они есть, но в zip попали) | Если закоммичено: пароли в истории; мусор в репозитории | `git ls-files .env '*.egg-info'`; если есть, `git rm --cached` |
| 9 | `django.contrib.auth` и `contenttypes` в обеих базах: 9 лишних таблиц (`auth_user` и т.д.) | У identity будет своя модель пользователя, конфликт с `auth_user` | Решить `AUTH_USER_MODEL` до первой миграции `users` (Тимур) |
| 10 | Фронт: `USE_MOCKS = true` зашит, прокси на бэкенд нет | Подключить настоящий бэк нельзя без правки кода | `FRONTEND_PROXY.md` (3 минуты) |
| 11 | `docs/testing/TEST_REPORT.md` устарел (12 тестов, macOS, 5 ноября) | Ввести в заблуждение на защите | Обновить после правки тестов |

## Как теперь запускать (после правок)

```
pip install -r requirements-dev.txt
python scripts/dev.py          # Postgres в Docker, роли, миграции, оба сервиса
python scripts/dev.py --no-docker   # если Postgres уже стоит
python scripts/dev.py --reset       # стереть данные БД и начать заново
pytest
```

Измерено на чистой базе без Docker: роли, базы и миграции обоих сервисов 1,0 с, повторный запуск 0,85 с. Старая цепочка в тех же условиях вообще не стартовала (пункт 1). Нужны только Python и Docker Desktop: `psql`, `bash`, `make` и WSL больше не нужны.

## Что внутри архива fix.zip
`scripts/dev.py`, `docker-compose.yml` (healthcheck, `--wait`, alpine), `pytest.ini`, `.gitattributes`, `requirements.txt`, `requirements-dev.txt`, `FRONTEND_PROXY.md`.
Положить в корень репозитория. Старые `scripts/init_db.*`, `scripts/migrate.*`, `all_tests/` можно удалить после того, как команда проверит.
