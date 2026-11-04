"""Начисления процентов (Алина). Детерминированные чистые функции."""
from py_common.money import Money


def accrue_day(balance: Money, rate_bps: int, day_count: int = 365) -> Money:
    raise NotImplementedError
