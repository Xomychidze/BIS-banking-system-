"""Ошибки в формате RFC 9457 (application/problem+json) с `code` и `correlation_id`."""
from rest_framework.response import Response
from rest_framework.views import exception_handler

CONTENT_TYPE = "application/problem+json"


class ProblemError(Exception):
    """Бизнес-ошибка. `code` должен быть из enum в openapi.yaml."""

    def __init__(self, code: str, title: str, status: int = 422, detail: str | None = None):
        super().__init__(title)
        self.code, self.title, self.status, self.detail = code, title, status, detail


def _body(request, status, title, code, detail=None, extra=None):
    body = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "code": code,
        "correlation_id": getattr(request, "correlation_id", ""),
    }
    if detail:
        body["detail"] = detail
    if extra:
        body.update(extra)
    return body


def problem_exception_handler(exc, context):
    request = context.get("request")
    if isinstance(exc, ProblemError):
        body = _body(request, exc.status, exc.title, exc.code, exc.detail)
        return Response(body, status=exc.status, content_type=CONTENT_TYPE)
    resp = exception_handler(exc, context)
    if resp is None:
        return None  # Django отдаст 500; TODO: общий internal_error
    code = {400: "validation_error", 401: "unauthorized", 403: "forbidden", 404: "account_not_found"}.get(
        resp.status_code, "internal_error"
    )
    body = _body(request, resp.status_code, str(getattr(exc, "default_detail", "Error")), code)
    return Response(body, status=resp.status_code, content_type=CONTENT_TYPE)
