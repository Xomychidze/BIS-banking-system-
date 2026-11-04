"""Конвертация (Алибек). Курсы из fx_rates; кросс через KZT; округление half-even."""
from py_common.money import Money


def convert(amount: Money, to_currency: str, rate_scaled: int, scale: int = 1_000_000) -> Money:
    """rate_scaled / scale это курс from->to. ЗАГЛУШКА."""
    raise NotImplementedError
