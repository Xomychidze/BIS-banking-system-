"""Вопрос bank -> identity: одобрен ли KYC у пользователя.

Статус KYC в JWT не кладём (он меняется), его спрашиваем у identity.
Кэшируем на 60 с ТОЛЬКО «approved»: после одобрения оператором клиент не ждёт.
Если identity недоступен, ЗАКРЫВАЕМ доступ (fail closed): без ответа деньги не двигаем.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from py_common.problem import ProblemError

CACHE_TTL = 60
_cache: dict[str, tuple[float, str]] = {}


def _enforced() -> bool:
    return os.environ.get("KYC_ENFORCEMENT", "1") != "0"


def _fetch(user_id: str) -> str:
    base = os.environ.get("IDENTITY_URL", "http://127.0.0.1:8002").rstrip("/")
    req = urllib.request.Request(
        f"{base}/internal/v1/users/{user_id}/kyc",
        headers={"X-Service-Key": os.environ.get("INTERNAL_SERVICE_KEY", "")},
    )
    try:
        with urllib.request.urlopen(req, timeout=2) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return "none"
        raise ProblemError("service_unavailable", "Не удалось проверить KYC", 503) from None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        raise ProblemError("service_unavailable", "Не удалось проверить KYC", 503) from None
    if not data.get("is_active", False):
        return "blocked"
    return str(data.get("kyc_status", "none"))


def get_kyc_status(user_id: str) -> str:
    now = time.monotonic()
    hit = _cache.get(user_id)
    if hit and now - hit[0] < CACHE_TTL:
        return hit[1]
    status = _fetch(user_id)
    if status == "approved":
        _cache[user_id] = (now, status)
    return status


def clear_cache() -> None:
    _cache.clear()


def require_kyc(user_id: str) -> None:
    """403 kyc_required, если KYC не одобрен; 503, если identity не ответил."""
    if not _enforced():
        return
    if get_kyc_status(str(user_id)) != "approved":
        raise ProblemError("kyc_required", "Нужно пройти KYC", 403, detail="Операция доступна после одобрения KYC")


def find_user_by_email(email: str) -> dict | None:
    """Пользователь по email или None. Если identity недоступен: 503 (деньги не двигаем)."""
    base = os.environ.get("IDENTITY_URL", "http://127.0.0.1:8002").rstrip("/")
    req = urllib.request.Request(
        f"{base}/internal/v1/users/by-email?" + urllib.parse.urlencode({"email": email}),
        headers={"X-Service-Key": os.environ.get("INTERNAL_SERVICE_KEY", "")},
    )
    try:
        with urllib.request.urlopen(req, timeout=2) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise ProblemError("service_unavailable", "Не удалось найти получателя", 503) from None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        raise ProblemError("service_unavailable", "Не удалось найти получателя", 503) from None
