import django
import pytest
from py_common.correlation import HEADER, CorrelationIdMiddleware
from py_common.problem import (
    CONTENT_TYPE,
    ProblemError,
    _body,
    problem_exception_handler,
)
from rest_framework.exceptions import MethodNotAllowed, NotAuthenticated, NotFound, ValidationError
from rest_framework.renderers import JSONRenderer

django.setup()


class FakeRequest:
    correlation_id = "test-123"


def render(response):
    response.accepted_renderer = JSONRenderer()
    response.accepted_media_type = CONTENT_TYPE
    response.renderer_context = {}
    response.render()
    return response


def test_problem_error_attributes():
    error = ProblemError(code="insufficient_funds", title="Insufficient funds", status=422, detail="Not enough balance")
    assert (error.code, error.title, error.status, error.detail) == (
        "insufficient_funds",
        "Insufficient funds",
        422,
        "Not enough balance",
    )
    assert error.errors is None


def test_problem_body():
    body = _body(FakeRequest(), 400, "Invalid request", "validation_error", detail="Invalid amount", extra={"field": "amount"})
    assert body == {
        "type": "about:blank",
        "title": "Invalid request",
        "status": 400,
        "code": "validation_error",
        "correlation_id": "test-123",
        "detail": "Invalid amount",
        "field": "amount",
    }


def test_problem_body_without_optional_fields():
    body = _body(None, 404, "Not found", "account_not_found")
    assert body["correlation_id"] == ""
    assert "detail" not in body
    assert body["status"] == 404


def test_business_error_is_rendered_as_problem_json():
    error = ProblemError("insufficient_funds", "Insufficient funds", 422, "Balance too low")
    response = render(problem_exception_handler(error, {"request": FakeRequest()}))
    assert response.status_code == 422
    assert response["Content-Type"].startswith(CONTENT_TYPE)
    assert response.data["code"] == "insufficient_funds"
    assert response.data["detail"] == "Balance too low"
    assert response.data["correlation_id"] == "test-123"


def test_business_error_with_field_errors():
    error = ProblemError("validation_error", "Ошибка", 422, errors=[{"field": "email", "message": "занят"}])
    response = problem_exception_handler(error, {"request": FakeRequest()})
    assert response.data["errors"] == [{"field": "email", "message": "занят"}]


@pytest.mark.parametrize(
    "exception, expected_status, expected_code",
    [
        (ValidationError("Invalid input"), 422, "validation_error"),
        (NotFound("missing"), 404, "not_found"),
        (MethodNotAllowed("PUT"), 405, "method_not_allowed"),
    ],
)
def test_drf_errors_are_mapped(exception, expected_status, expected_code):
    response = problem_exception_handler(exception, {"request": FakeRequest()})
    assert response.status_code == expected_status
    assert response.data["code"] == expected_code
    assert response.data["correlation_id"] == "test-123"
    assert response.data["status"] == expected_status


def test_validation_errors_are_flattened_per_field():
    exc = ValidationError({"email": ["плохой email"], "password": ["слишком короткий"]})
    response = problem_exception_handler(exc, {"request": FakeRequest()})
    assert response.data["errors"] == [
        {"field": "email", "message": "плохой email"},
        {"field": "password", "message": "слишком короткий"},
    ]


def test_not_authenticated_is_401_unauthorized():
    response = problem_exception_handler(NotAuthenticated(), {"request": FakeRequest()})
    assert response.status_code == 401
    assert response.data["code"] == "unauthorized"


def test_unknown_error_becomes_safe_500_without_leaking_details():
    response = problem_exception_handler(RuntimeError("secret db password is hunter2"), {"request": FakeRequest()})
    assert response.status_code == 500
    assert response.data["code"] == "internal_error"
    assert "hunter2" not in str(response.data)


def test_correlation_id_in_body_matches_context_set_by_middleware():
    seen = {}

    def view(request):
        response = problem_exception_handler(NotFound(), {"request": request})
        seen["body_id"] = response.data["correlation_id"]
        return response

    request = type("R", (), {"headers": {}})()
    response = CorrelationIdMiddleware(view)(request)
    assert seen["body_id"] == response[HEADER]  # раньше эти два id различались
