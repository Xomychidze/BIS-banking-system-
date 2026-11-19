"""Idempotency-Key для денежных POST.

    @idempotent(IdempotencyRecord)
    def post(self, request): ...

Как работает (всё в ОДНОЙ транзакции с самой операцией, поэтому нельзя «списать, но не запомнить»):
  1. Нет заголовка -> 422 idempotency_key_required.
  2. Ключ уже есть и тело запроса то же -> возвращаем сохранённый ответ + заголовок Idempotent-Replay: true.
  3. Ключ есть, но тело другое -> 422 idempotency_conflict.
  4. Ключа нет -> выполняем операцию. Результат сохраняется, в том числе бизнес-отказ (ProblemError):
     повтор получит тот же отказ. Любая другая ошибка (500) откатывает всё, включая ключ: можно повторить.
Два одновременных запроса с одним ключом: второй ждёт первого на уникальном индексе и получает его ответ.
Ключ привязан к пользователю (чужой ключ не пересечётся).
"""
import hashlib
import re
from functools import wraps

from django.db import transaction
from rest_framework.response import Response

from py_common.problem import ProblemError, problem_response

HEADER = "Idempotency-Key"
_KEY = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")


def _fingerprint(request) -> str:
    h = hashlib.sha256()
    h.update(request.method.encode())
    h.update(b"\0" + request.path.encode() + b"\0")
    h.update(request.body or b"")
    return h.hexdigest()


def idempotent(model):
    """model: Django-модель с полями user_id, key, request_hash, response_status, response_body."""

    def decorator(view_method):
        @wraps(view_method)
        def wrapper(self, request, *args, **kwargs):
            key = request.headers.get(HEADER, "")
            if not key:
                raise ProblemError("idempotency_key_required", "Нужен заголовок Idempotency-Key", 422)
            if not _KEY.match(key):
                raise ProblemError("validation_error", "Idempotency-Key: 8-128 символов [A-Za-z0-9._:-]", 422)
            user_id, fingerprint = request.user.id, _fingerprint(request)

            with transaction.atomic():
                record, created = model.objects.get_or_create(
                    user_id=user_id, key=key, defaults={"request_hash": fingerprint}
                )
                if not created:
                    if record.request_hash != fingerprint:
                        raise ProblemError(
                            "idempotency_conflict", "Этот Idempotency-Key уже использован с другим запросом", 422
                        )
                    replay = Response(record.response_body, status=record.response_status,
                                      content_type="application/problem+json" if record.response_status >= 400 else None)
                    replay["Idempotent-Replay"] = "true"
                    return replay
                try:
                    with transaction.atomic():  # savepoint: отказ откатывает эффект, но не ключ
                        response = view_method(self, request, *args, **kwargs)
                except ProblemError as exc:
                    response = problem_response(request, exc.status, exc.code, exc.title, exc.detail, exc.errors)
                record.response_status = response.status_code
                record.response_body = response.data
                record.save(update_fields=["response_status", "response_body"])
                return response

        return wrapper

    return decorator
