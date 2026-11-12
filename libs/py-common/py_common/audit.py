"""Запись аудита в той же транзакции, что и действие.

Использование (внутри transaction.atomic() основной операции):

    with transaction.atomic():
        ...перевод...
        write_audit(actor=str(user.id), action="transfer.create",
                    object=("transfer", str(t.id)), details={"amount_minor": 100})

Если основная операция откатывается, откатывается и запись аудита.
Подключить в INSTALLED_APPS сервиса: "py_common.auditlog".
Секреты (пароли, токены) в details не класть: такие ключи заменяются на "***".
"""
from django.db import transaction

from py_common.correlation import get_correlation_id

_SECRET_KEYS = ("password", "token", "secret", "authorization", "api_key")


class AuditError(RuntimeError):
    pass


def _scrub(value):
    if isinstance(value, dict):
        return {
            k: "***" if any(s in str(k).lower() for s in _SECRET_KEYS) else _scrub(v)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_scrub(v) for v in value]
    return value


def write_audit(actor, action, object, details=None):
    """object: ("тип", "id") или строка "тип:id" / "тип"."""
    from py_common.auditlog.models import AuditLog

    if not transaction.get_connection().in_atomic_block:
        raise AuditError("write_audit нужно вызывать внутри transaction.atomic() основной операции")

    if isinstance(object, (tuple, list)):
        object_type, object_id = str(object[0]), str(object[1])
    else:
        object_type, _, object_id = str(object).partition(":")

    return AuditLog.objects.create(
        actor=str(actor),
        action=action,
        object_type=object_type,
        object_id=object_id,
        details=_scrub(details or {}),
        correlation_id=get_correlation_id() or "",
    )
