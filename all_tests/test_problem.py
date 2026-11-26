
import pytest
import django

from django.conf import settings

# Configure Django for standalone unit tests
if not settings.configured:
    settings.configure(
        SECRET_KEY="test-only-secret",
        REST_FRAMEWORK={},
        INSTALLED_APPS=[],
        USE_I18N=False,
    )

django.setup()

from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.renderers import JSONRenderer

from py_common.problem import (
    CONTENT_TYPE,
    ProblemError,
    _body,
    problem_exception_handler,
)


class FakeRequest:
    correlation_id = "test-123"


def test_problem_error_attributes():
    error = ProblemError(
        code="insufficient_funds",
        title="Insufficient funds",
        status=422,
        detail="Not enough balance",
    )

    assert error.code == "insufficient_funds"
    assert error.title == "Insufficient funds"
    assert error.status == 422
    assert error.detail == "Not enough balance"


def test_problem_body():
    body = _body(
        FakeRequest(),
        400,
        "Invalid request",
        "validation_error",
        detail="Invalid amount",
        extra={"field": "amount"},
    )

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
    body = _body(
        None,
        404,
        "Not found",
        "account_not_found",
    )

    assert body["correlation_id"] == ""
    assert "detail" not in body
    assert "type" in body
    assert body["status"] == 404


def test_problem_exception_handler_business_error():
    error = ProblemError(
        "insufficient_funds",
        "Insufficient funds",
        422,
        "Balance too low",
    )

    response = problem_exception_handler(
        error,
        {"request": FakeRequest()},
    )

    assert response.status_code == 422

    # Render the DRF response as JSON
    response.accepted_renderer = JSONRenderer()
    response.accepted_media_type = CONTENT_TYPE
    response.renderer_context = {}
    response.render()

    assert response["Content-Type"].startswith(CONTENT_TYPE)

    assert response.data["code"] == "insufficient_funds"
    assert response.data["detail"] == "Balance too low"
    assert response.data["correlation_id"] == "test-123"
    assert response.data["status"] == 422


@pytest.mark.parametrize(
    "exception, expected_status, expected_code",
    [
        (
            ValidationError("Invalid input"),
            422,
            "validation_error",
        ),
        (
            NotFound("Account missing"),
            404,
            "not_found",
        ),
    ],
)
def test_problem_exception_handler_drf_errors(
    exception,
    expected_status,
    expected_code,
):
    response = problem_exception_handler(
        exception,
        {"request": FakeRequest()},
    )

    assert response.status_code == expected_status
    assert response.data["code"] == expected_code
    assert response.data["correlation_id"] == "test-123"
    assert response.data["status"] == expected_status


def test_problem_exception_handler_unknown_error():
    response = problem_exception_handler(
        RuntimeError("Unexpected failure"),
        {"request": FakeRequest()},
    )

    assert response.status_code == 500
    assert response.data["code"] == "internal_error"
    assert response.data["correlation_id"] == "test-123"
