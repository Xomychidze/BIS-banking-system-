"""Ошибки в формате RFC 9457 (application/problem+json) с `code` и `correlation_id`.

Единая точка для всех сервисов: DRF-исключения, бизнес-ошибки (ProblemError)
и непойманные исключения превращаются в одинаковое тело.
"""
import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404, JsonResponse
from rest_framework import exceptions as drf
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import set_rollback

from py_common.correlation import get_correlation_id

CONTENT_TYPE = "application/problem+json"
log = logging.getLogger("py_common.problem")


class ProblemError(Exception):
    """Бизнес-ошибка. `code` должен быть из enum в openapi.yaml."""

    def __init__(self, code: str, title: str, status: int = 422, detail: str | None = None, errors: list | None = None,
                 headers: dict | None = None):
        super().__init__(title)
        self.code, self.title, self.status, self.detail, self.errors = code, title, status, detail, errors
        self.headers = headers


def _cid(request) -> str:
    # contextvar (его ставит middleware) главнее: он совпадает с заголовком ответа
    return get_correlation_id() or getattr(request, "correlation_id", "") or ""


def _body(request, status, title, code, detail=None, extra=None):
    body = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "code": code,
        "correlation_id": _cid(request),
    }
    if detail:
        body["detail"] = detail
    if extra:
        body.update(extra)
    return body


def problem_response(request, status, code, title, detail=None, errors=None, headers=None):
    """Готовый DRF Response. Используйте его во view вместо своих _problem."""
    extra = {"errors": errors} if errors else None
    return Response(
        _body(request, status, title, code, detail, extra),
        status=status,
        content_type=CONTENT_TYPE,
        headers=headers,
    )


def _flatten(detail, field=""):
    """{'amount': ['плохо']} -> [{'field': 'amount', 'message': 'плохо'}]"""
    if isinstance(detail, dict):
        out = []
        for key, value in detail.items():
            out += _flatten(value, f"{field}.{key}" if field else str(key))
        return out
    if isinstance(detail, list):
        out = []
        for item in detail:
            out += _flatten(item, field)
        return out
    return [{"field": field or "non_field_errors", "message": str(detail)}]


# DRF-исключение -> (status, code, title)
_MAP = [
    (drf.ValidationError, 422, "validation_error", "Ошибка валидации"),
    (drf.ParseError, 422, "validation_error", "Некорректный запрос"),
    (drf.NotAuthenticated, 401, "unauthorized", "Требуется вход"),
    (drf.AuthenticationFailed, 401, "unauthorized", "Требуется вход"),
    (drf.PermissionDenied, 403, "forbidden", "Доступ запрещён"),
    (drf.NotFound, 404, "not_found", "Не найдено"),
    (drf.MethodNotAllowed, 405, "method_not_allowed", "Метод не поддерживается"),
    (drf.Throttled, 429, "rate_limited", "Слишком много запросов"),
]


def problem_exception_handler(exc, context):
    request = context.get("request")

    if isinstance(exc, ProblemError):
        return problem_response(request, exc.status, exc.code, exc.title, exc.detail, exc.errors, headers=exc.headers)

    if isinstance(exc, Http404):
        exc = drf.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = drf.PermissionDenied()

    if isinstance(exc, drf.APIException):
        set_rollback()
        status, code, title = exc.status_code, None, None
        for klass, st, cd, tt in _MAP:
            if isinstance(exc, klass):
                status, code, title = st, cd, tt
                break
        if code is None:  # 406, 415 и прочее
            code = "internal_error" if status >= 500 else "validation_error"
            title = "Ошибка запроса"
        headers = {}
        if getattr(exc, "auth_header", None):
            headers["WWW-Authenticate"] = exc.auth_header
        if getattr(exc, "wait", None):
            headers["Retry-After"] = str(int(exc.wait))
        if isinstance(exc, drf.ValidationError):
            return problem_response(request, status, code, title, errors=_flatten(exc.detail), headers=headers)
        return problem_response(request, status, code, title, detail=str(exc.detail), headers=headers)

    # Непойманное исключение: пишем в лог со стеком, клиенту отдаём безопасный 500
    log.error("unhandled exception", exc_info=exc)
    set_rollback()
    return problem_response(request, 500, "internal_error", "Внутренняя ошибка")


# Для urls.py (работают при DEBUG=0): handler404 / handler500 для не-DRF путей
def django_not_found(request, exception=None):
    return JsonResponse(_body(request, 404, "Не найдено", "not_found"), status=404, content_type=CONTENT_TYPE)


def django_server_error(request):
    return JsonResponse(
        _body(request, 500, "Внутренняя ошибка", "internal_error"), status=500, content_type=CONTENT_TYPE
    )


@api_view(["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
@authentication_classes([])
@permission_classes([AllowAny])
def not_found_view(request):
    """Последний маршрут в urls.py: неизвестный путь -> 404 problem+json (в том числе при DEBUG=1,
    где handler404 не работает и Django показывает HTML-страницу)."""
    raise drf.NotFound()
