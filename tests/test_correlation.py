
import uuid
from types import SimpleNamespace

from py_common.correlation import (
    HEADER,
    CorrelationIdMiddleware,
)


def test_existing_correlation_id_is_preserved():
    request = SimpleNamespace(
        headers={HEADER: "bank-request-123"}
    )

    def get_response(req):
        assert req.correlation_id == "bank-request-123"
        return {}

    middleware = CorrelationIdMiddleware(get_response)

    response = middleware(request)

    assert request.correlation_id == "bank-request-123"
    assert response[HEADER] == "bank-request-123"


def test_missing_correlation_id_is_generated():
    request = SimpleNamespace(headers={})

    middleware = CorrelationIdMiddleware(
        lambda req: {}
    )

    response = middleware(request)

    generated_id = request.correlation_id

    assert generated_id
    assert str(uuid.UUID(generated_id)) == generated_id
    assert response[HEADER] == generated_id


def test_empty_correlation_id_is_replaced():
    request = SimpleNamespace(
        headers={HEADER: ""}
    )

    middleware = CorrelationIdMiddleware(
        lambda req: {}
    )

    response = middleware(request)

    assert request.correlation_id != ""
    assert str(uuid.UUID(request.correlation_id)) == request.correlation_id
    assert response[HEADER] == request.correlation_id


def test_middleware_calls_next_handler_once():
    calls = []

    def get_response(request):
        calls.append(request.correlation_id)
        return {"status": "ok"}

    request = SimpleNamespace(
        headers={HEADER: "trace-456"}
    )

    middleware = CorrelationIdMiddleware(get_response)

    response = middleware(request)

    assert calls == ["trace-456"]
    assert response["status"] == "ok"
    assert response[HEADER] == "trace-456"


def test_different_requests_generate_different_ids():
    middleware = CorrelationIdMiddleware(
        lambda req: {}
    )

    request1 = SimpleNamespace(headers={})
    request2 = SimpleNamespace(headers={})

    middleware(request1)
    middleware(request2)

    assert request1.correlation_id != request2.correlation_id
