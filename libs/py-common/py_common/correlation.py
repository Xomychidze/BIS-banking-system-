"""Correlation id: берём X-Correlation-Id или генерируем, кладём в request и ответ."""
import uuid

HEADER = "X-Correlation-Id"


class CorrelationIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        cid = request.headers.get(HEADER) or str(uuid.uuid4())
        request.correlation_id = cid
        response = self.get_response(request)
        response[HEADER] = cid
        return response
