"""Защита входа от перебора пароля.

Считаем неудачные входы по email из журнала аудита (action auth.login_failed) за окно.
Журнал общий для всех процессов gunicorn, поэтому счётчик не теряется (в отличие от кэша в памяти).
Считаем и несуществующие email, чтобы ответ не выдавал, есть ли такой пользователь.
Перебор с разных IP режет Caddy; здесь защита самого аккаунта.
"""
import os
from datetime import timedelta

from django.utils import timezone
from py_common.auditlog.models import AuditLog
from py_common.problem import ProblemError


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def check_login_allowed(email: str) -> None:
    """Бросает 429 с Retry-After, если за окно слишком много неудач. Вызывать ДО проверки пароля."""
    max_failures = _int("LOGIN_MAX_FAILURES", 5)
    window = timedelta(minutes=_int("LOGIN_LOCK_MINUTES", 15))
    now = timezone.now()
    recent = list(
        AuditLog.objects.filter(action="auth.login_failed", created_at__gte=now - window, details__email=email[:254])
        .order_by("-created_at")
        .values_list("created_at", flat=True)[:max_failures]
    )
    if len(recent) >= max_failures:
        retry_after = max(1, int((recent[-1] + window - now).total_seconds()))
        raise ProblemError(
            "rate_limited", "Слишком много неудачных попыток входа", 429,
            detail=f"Повторите через {retry_after} с", headers={"Retry-After": str(retry_after)},
        )
