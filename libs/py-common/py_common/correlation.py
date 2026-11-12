"""Correlation id: берём X-Correlation-Id или генерируем, кладём в request и ответ."""
import uuid
from contextvars import ContextVar

HEADER = "X-Correlation-Id"

_current: ContextVar[str | None] = ContextVar("correlation_id", default=None)


def get_correlation_id() -> str | None:
    """id текущего запроса (None вне запроса). Нужен аудиту и логам."""
    return _current.get()


class CorrelationIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        cid = request.headers.get(HEADER) or str(uuid.uuid4())
        request.correlation_id = cid
        token = _current.set(cid)
        try:
            response = self.get_response(request)
        finally:
            _current.reset(token)
        response[HEADER] = cid
        return response
