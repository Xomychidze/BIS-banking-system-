"""Начисления процентов (Алина). Детерминированные чистые функции."""
from py_common.money import Money


def accrued_total_minor(P: int, rate_bps: int, days: int, day_count: int = 365) -> int:
    """Накопленные проценты за `days` дней, в minor units."""
    return (2 * P * rate_bps * days + 10000 * day_count) // (2 * 10000 * day_count)


def accrue_day(
    balance: Money, rate_bps: int, day_count: int = 365, day: int = 1
) -> Money:
    """Проценты за `day`-й день = разница накопленных за day и day-1."""
    if day < 1 or rate_bps < 0 or day_count <= 0:
        raise ValueError("қате параметрлер")
    P = balance.amount_minor
    now = accrued_total_minor(P, rate_bps, day, day_count)
    prev = accrued_total_minor(P, rate_bps, day - 1, day_count)
    return Money(now - prev, balance.currency)


def accrue_total(
    balance: Money, rate_bps: int, days: int, day_count: int = 365
) -> Money:
    """Проценты за весь срок."""
    if days < 0 or rate_bps < 0 or day_count <= 0:
        raise ValueError("қате параметрлер")
    total = accrued_total_minor(balance.amount_minor, rate_bps, days, day_count)
    return Money(total, balance.currency)