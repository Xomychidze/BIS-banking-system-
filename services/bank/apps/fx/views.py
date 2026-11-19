"""API курсов и конвертации (А3). Контракт: openapi.yaml, тег fx."""
import json
import uuid
from datetime import UTC

from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from py_common.money import CURRENCY_EXPONENT, Money, MoneyError

from .convert import RateNotFound, convert_with_rates

# Модель импортируется внутри функций: так чистую логику можно тестировать без БД.
RATE_SCALE = 1_000_000  # должен совпадать с RATE_SCALE в apps/fx/models.py


def _list_rates():
    from .models import FxRate

    return list(
        FxRate.objects.order_by("from_currency", "to_currency").values_list(
            "from_currency", "to_currency", "rate_scaled", "updated_at"
        )
    )


def _load_rates() -> dict[tuple[str, str], int]:
    from .models import FxRate

    rows = FxRate.objects.values_list("from_currency", "to_currency", "rate_scaled")
    return {(src, dst): rate for src, dst, rate in rows}


def _iso(moment) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _money(value: Money) -> dict:
    return {"amount_minor": value.amount_minor, "currency": value.currency}


def _problem(request, status, code, title, detail=None, errors=None):
    """Ответ application/problem+json (RFC 9457), как в openapi.yaml (Problem).

    Если в py_common/problem.py есть готовый помощник, можно заменить им.
    """
    correlation_id = request.headers.get("X-Correlation-Id") or str(uuid.uuid4())
    body = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "code": code,
        "correlation_id": correlation_id,
    }
    if detail:
        body["detail"] = detail
    if errors:
        body["errors"] = errors
    response = HttpResponse(
        json.dumps(body, ensure_ascii=False),
        status=status,
        content_type="application/problem+json",
    )
    response["X-Correlation-Id"] = correlation_id
    return response


@require_GET
def rates(_request):
    items = [
        {
            "from_currency": src,
            "to_currency": dst,
            "rate_scaled": rate,
            "scale": RATE_SCALE,
            "updated_at": _iso(updated_at),
        }
        for src, dst, rate, updated_at in _list_rates()
    ]
    return JsonResponse({"items": items})


def _parse_amount(value, errors):
    if not isinstance(value, dict):
        errors.append({"field": "amount", "message": "ожидается объект {amount_minor, currency}"})
        return None
    try:
        return Money(value.get("amount_minor"), value.get("currency"))
    except MoneyError as exc:
        errors.append({"field": "amount", "message": str(exc)})
        return None


@csrf_exempt  # API работает с Bearer-токеном, не с cookie-сессией
@require_POST
def convert_view(request):
    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        return _problem(request, 422, "validation_error", "Некорректный JSON")
    if not isinstance(payload, dict):
        return _problem(request, 422, "validation_error", "Тело запроса должно быть объектом")

    errors = []
    amount = _parse_amount(payload.get("amount"), errors)
    to_currency = payload.get("to_currency")
    if not isinstance(to_currency, str) or to_currency not in CURRENCY_EXPONENT:
        errors.append({"field": "to_currency", "message": "неизвестная валюта"})
    if errors:
        return _problem(request, 422, "validation_error", "Ошибка валидации", errors=errors)

    rate_table = _load_rates()
    via_kzt = amount.currency != to_currency and (amount.currency, to_currency) not in rate_table
    try:
        result = convert_with_rates(amount, to_currency, rate_table, RATE_SCALE)
    except RateNotFound:
        return _problem(
            request,
            404,
            "fx_rate_not_found",
            "Курс не найден",
            detail=f"Нет курса {amount.currency}->{to_currency}",
        )
    except MoneyError as exc:
        return _problem(request, 422, "validation_error", "Ошибка валидации", detail=str(exc))
    return JsonResponse({"from": _money(amount), "to": _money(result), "via_kzt": via_kzt})