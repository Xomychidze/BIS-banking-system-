"""Конвертация (Алина). Курсы из fx_rates; кросс через KZT; округление half-even."""
from collections.abc import Mapping

from py_common.money import CURRENCY_EXPONENT, Money, MoneyError, round_half_even

SCALE = 1_000_000  # должен совпадать с RATE_SCALE в apps/fx/models.py
BASE_CURRENCY = "KZT"


class RateNotFound(MoneyError):
    pass


def _check_rate(rate_scaled: int, scale: int) -> None:
    for v in (rate_scaled, scale):
        if isinstance(v, bool) or not isinstance(v, int):
            raise MoneyError("rate_scaled и scale должны быть int")
    if rate_scaled <= 0 or scale <= 0:
        raise MoneyError("rate_scaled и scale должны быть > 0")


def convert(amount: Money, to_currency: str, rate_scaled: int, scale: int = SCALE) -> Money:
    """rate_scaled / scale это курс from->to. Один шаг, округление half-even.

    Всё считается целыми числами: сумма * rate_scaled / scale, с поправкой
    на разное число знаков после запятой у валют (CURRENCY_EXPONENT).
    """
    _check_rate(rate_scaled, scale)
    if to_currency not in CURRENCY_EXPONENT:
        raise MoneyError(f"unknown currency {to_currency}")
    exp_from = CURRENCY_EXPONENT[amount.currency]
    exp_to = CURRENCY_EXPONENT[to_currency]
    numerator = amount.amount_minor * rate_scaled * 10**exp_to
    denominator = scale * 10**exp_from
    return Money(round_half_even(numerator, denominator), to_currency)


def convert_with_rates(
    amount: Money,
    to_currency: str,
    rates: Mapping[tuple[str, str], int],
    scale: int = SCALE,
) -> Money:
    """Прямой курс, если он есть; иначе два шага через KZT (USD -> KZT -> EUR).

    ВАЖНО: при кроссе каждый шаг округляется отдельно (half-even). Промежуточная
    сумма в KZT округляется до тиынов, и только потом идёт второй шаг. Поэтому
    результат может отличаться от расчёта "одним шагом" по составному курсу.
    Обратные курсы (EUR->USD из USD->EUR) не выводятся: берём только то, что есть в rates.
    """
    source = amount.currency
    if source == to_currency:
        return amount
    direct = rates.get((source, to_currency))
    if direct is not None:
        return convert(amount, to_currency, direct, scale)
    first = rates.get((source, BASE_CURRENCY))
    second = rates.get((BASE_CURRENCY, to_currency))
    if first is None or second is None:
        raise RateNotFound(f"нет курса {source}->{to_currency}")
    in_kzt = convert(amount, BASE_CURRENCY, first, scale)
    return convert(in_kzt, to_currency, second, scale)