import json
from datetime import UTC, datetime
from unittest.mock import patch

from django.test import RequestFactory
from py_common.correlation import CorrelationIdMiddleware

from apps.fx import views

RATES = {
    ("USD", "KZT"): 450_000_000,
    ("KZT", "EUR"): 2_000,
    ("EUR", "KZT"): 500_000_000,
}


def call(view, request):
    """Как в проде: через CorrelationIdMiddleware, затем рендер DRF-ответа."""
    response = CorrelationIdMiddleware(view)(request)
    response.render()
    return response


def post(body, **extra):
    request = RequestFactory().post(
        "/api/v1/fx/convert", data=json.dumps(body), content_type="application/json", **extra
    )
    with patch.object(views, "_load_rates", return_value=RATES):
        return call(views.convert_view, request)


def data(response):
    return json.loads(response.content)


def test_rates_list():
    moment = datetime(2026, 11, 19, 9, 0, tzinfo=UTC)
    rows = [("USD", "KZT", 450_000_000, moment)]
    with patch.object(views, "_list_rates", return_value=rows):
        response = call(views.rates, RequestFactory().get("/api/v1/fx/rates"))
    assert response.status_code == 200
    assert data(response) == {
        "items": [
            {
                "from_currency": "USD",
                "to_currency": "KZT",
                "rate_scaled": 450_000_000,
                "scale": 1_000_000,
                "updated_at": "2026-11-19T09:00:00Z",
            }
        ]
    }


def test_convert_direct():
    response = post({"amount": {"amount_minor": 10_000, "currency": "USD"}, "to_currency": "KZT"})
    assert response.status_code == 200
    assert data(response) == {
        "from": {"amount_minor": 10_000, "currency": "USD"},
        "to": {"amount_minor": 4_500_000, "currency": "KZT"},
        "via_kzt": False,
    }


def test_convert_via_kzt():
    response = post({"amount": {"amount_minor": 1001, "currency": "USD"}, "to_currency": "EUR"})
    assert response.status_code == 200
    body = data(response)
    assert body["to"] == {"amount_minor": 901, "currency": "EUR"}
    assert body["via_kzt"] is True


def test_convert_same_currency():
    response = post({"amount": {"amount_minor": 500, "currency": "KZT"}, "to_currency": "KZT"})
    assert response.status_code == 200
    body = data(response)
    assert body["to"] == {"amount_minor": 500, "currency": "KZT"}
    assert body["via_kzt"] is False


def test_rate_not_found_404():
    response = post({"amount": {"amount_minor": 100, "currency": "EUR"}, "to_currency": "USD"})
    assert response.status_code == 404
    assert response["Content-Type"] == "application/problem+json"
    body = data(response)
    assert body["code"] == "fx_rate_not_found"
    assert body["status"] == 404
    assert body["correlation_id"]


def test_invalid_json_422():
    request = RequestFactory().post("/api/v1/fx/convert", data="{oops", content_type="application/json")
    response = call(views.convert_view, request)
    assert response.status_code == 422
    assert data(response)["code"] == "validation_error"


def test_float_amount_422():
    response = post({"amount": {"amount_minor": 1.5, "currency": "USD"}, "to_currency": "KZT"})
    assert response.status_code == 422
    body = data(response)
    assert body["code"] == "validation_error"
    assert body["errors"][0]["field"] == "amount"


def test_negative_amount_422():
    response = post({"amount": {"amount_minor": -100, "currency": "USD"}, "to_currency": "KZT"})
    assert response.status_code == 422
    assert data(response)["errors"][0]["field"] == "amount"


def test_unknown_currency_422():
    response = post({"amount": {"amount_minor": 100, "currency": "USD"}, "to_currency": "XXX"})
    assert response.status_code == 422
    assert data(response)["errors"][0]["field"] == "to_currency"


def test_missing_fields_422():
    response = post({})
    assert response.status_code == 422
    fields = [error["field"] for error in data(response)["errors"]]
    assert fields == ["amount", "to_currency"]


def test_correlation_id_is_echoed_and_matches_body():
    response = post(
        {"amount": {"amount_minor": 100, "currency": "EUR"}, "to_currency": "USD"},
        HTTP_X_CORRELATION_ID="abc-123",
    )
    assert data(response)["correlation_id"] == "abc-123"
    assert response["X-Correlation-Id"] == "abc-123"


def test_generated_correlation_id_matches_header_and_body():
    # баг из раздела 5: без входящего заголовка id в теле и в заголовке были разными
    response = post({"amount": {"amount_minor": 100, "currency": "EUR"}, "to_currency": "USD"})
    assert data(response)["correlation_id"] == response["X-Correlation-Id"]


def test_get_not_allowed_on_convert_is_problem_json():
    response = call(views.convert_view, RequestFactory().get("/api/v1/fx/convert"))
    assert response.status_code == 405
    assert response["Content-Type"] == "application/problem+json"
    assert data(response)["code"] == "method_not_allowed"
