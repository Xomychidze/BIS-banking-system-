"""Refresh-токены: выпуск, ротация с обнаружением повторного использования, отзыв."""
import hashlib
import os
import secrets
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from py_common.audit import write_audit
from py_common.problem import ProblemError

from .models import RefreshToken

COOKIE_NAME = "refresh_token"
COOKIE_PATH = "/api/v1/auth"


def refresh_ttl() -> timedelta:
    return timedelta(days=int(os.environ.get("REFRESH_TTL_DAYS", "7")))


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_refresh(user, family_id=None) -> str:
    """Создаёт запись и возвращает сырой токен (в БД он не хранится). Вызывать внутри atomic."""
    raw = secrets.token_urlsafe(48)
    RefreshToken.objects.create(
        user=user,
        family_id=family_id or uuid.uuid4(),
        token_hash=_hash(raw),
        expires_at=timezone.now() + refresh_ttl(),
    )
    return raw


def reuse_grace() -> timedelta:
    return timedelta(seconds=int(os.environ.get("REFRESH_REUSE_GRACE_SECONDS", "5")))


def _in_grace(row, now) -> bool:
    """Токен погашен только что ротацией (а не выходом), и семья жива."""
    return (
        row.user.is_active
        and now - row.revoked_at <= reuse_grace()
        and RefreshToken.objects.filter(family_id=row.family_id, revoked_at__isnull=True).exists()
    )


def _unauthorized():
    return ProblemError("unauthorized", "Требуется вход", 401)


def rotate_refresh(raw: str | None):
    """Меняет refresh на новый. Возвращает (user, new_raw) или бросает 401.
    new_raw is None: параллельный повтор в окне REFRESH_REUSE_GRACE_SECONDS, cookie менять не нужно.

    Ошибка бросается ПОСЛЕ транзакции: иначе откат стёр бы отзыв семьи и запись аудита.
    """
    if not raw:
        raise _unauthorized()
    failed = False
    result = None
    with transaction.atomic():
        row = RefreshToken.objects.select_for_update().select_related("user").filter(token_hash=_hash(raw)).first()
        now = timezone.now()
        if row is None:
            failed = True
        elif row.revoked_at is not None and _in_grace(row, now):
            # Два refresh почти одновременно (две вкладки, повтор запроса): проигравший получает
            # только новый access. Cookie не трогаем: у браузера уже лежит токен победителя.
            result = (row.user, None)
        elif row.revoked_at is not None:
            # Токен уже использован давно: это кража. Отзываем всю семью.
            RefreshToken.objects.filter(family_id=row.family_id, revoked_at__isnull=True).update(revoked_at=now)
            write_audit(str(row.user_id), "auth.refresh_reuse_detected", ("user", str(row.user_id)),
                        {"family_id": str(row.family_id)})
            failed = True
        elif row.expires_at <= now or not row.user.is_active:
            failed = True
        else:
            row.revoked_at = now
            row.save(update_fields=["revoked_at"])
            result = (row.user, issue_refresh(row.user, family_id=row.family_id))
    if failed:
        raise _unauthorized()
    return result


def revoke_family(raw: str | None, actor_fallback="anonymous"):
    """Выход: отзывает всю семью токена. Тихо, если токена нет."""
    if not raw:
        return
    with transaction.atomic():
        row = RefreshToken.objects.filter(token_hash=_hash(raw)).first()
        if row is None:
            return
        RefreshToken.objects.filter(family_id=row.family_id, revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )
        write_audit(str(row.user_id), "auth.logout", ("user", str(row.user_id)))
