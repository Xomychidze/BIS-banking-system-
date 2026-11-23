"""API курсов и конвертации (А3). Контракт: openapi.yaml, тег fx. Теперь на DRF:
аутентификация, права и ошибки идут через общие настройки."""
from datetime import UTC

from py_common.money import CURRENCY_EXPONENT, Money, MoneyError
from py_common.problem import ProblemError
from rest_framework.decorators import api_view
from rest_framework.response import Response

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


@api_view(["GET"])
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
    return Response({"items": items})


def _parse_amount(value, errors):
    if not isinstance(value, dict):
        errors.append({"field": "amount", "message": "ожидается объект {amount_minor, currency}"})
        return None
    try:
        amount = Money(value.get("amount_minor"), value.get("currency"))
    except MoneyError as exc:
        errors.append({"field": "amount", "message": str(exc)})
        return None
    if amount.amount_minor < 0:
        errors.append({"field": "amount", "message": "сумма не может быть отрицательной"})
        return None
    return amount


@api_view(["POST"])
def convert_view(request):
    payload = request.data
    if not isinstance(payload, dict):
        raise ProblemError("validation_error", "Тело запроса должно быть объектом", 422)

    errors = []
    amount = _parse_amount(payload.get("amount"), errors)
    to_currency = payload.get("to_currency")
    if not isinstance(to_currency, str) or to_currency not in CURRENCY_EXPONENT:
        errors.append({"field": "to_currency", "message": "неизвестная валюта"})
    if errors:
        raise ProblemError("validation_error", "Ошибка валидации", 422, errors=errors)

    rate_table = _load_rates()
    via_kzt = amount.currency != to_currency and (amount.currency, to_currency) not in rate_table
    try:
        result = convert_with_rates(amount, to_currency, rate_table, RATE_SCALE)
    except RateNotFound:
        raise ProblemError(
            "fx_rate_not_found", "Курс не найден", 404, detail=f"Нет курса {amount.currency}->{to_currency}"
        ) from None
    except MoneyError as exc:
        raise ProblemError("validation_error", "Ошибка валидации", 422, detail=str(exc)) from None
    return Response({"from": _money(amount), "to": _money(result), "via_kzt": via_kzt})
