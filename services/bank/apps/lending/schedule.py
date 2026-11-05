"""График платежей (Алина)."""
import calendar
from datetime import date
from fractions import Fraction

from py_common.money import Money, round_half_up, split


def _add_months(start: date, months: int) -> date:
    years, m0 = divmod(start.month - 1 + months, 12)
    year, month = start.year + years, m0 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _interest(balance: int, rate_bps: int) -> int:
    return round_half_up(balance * rate_bps, 12 * 10000)


def _annuity_payment(P: int, rate_bps: int, n: int) -> int:
    if rate_bps == 0:
        return round_half_up(P, n)
    r = Fraction(rate_bps, 12 * 10000)
    growth = (1 + r) ** n
    pay = P * r * growth / (growth - 1)
    return round_half_up(pay.numerator, pay.denominator)


def build_schedule(
    principal: Money, rate_bps: int, term_months: int, start_date: date, kind: str
):
    """kind: annuity | differentiated.
    Возвращает [(due_date, principal_part, interest_part, balance)]."""
    P = principal.amount_minor
    cur = principal.currency
    if P <= 0 or term_months <= 0 or rate_bps < 0:
        raise ValueError("қате параметрлер")
    if kind not in ("annuity", "differentiated"):
        raise ValueError("kind: annuity | differentiated")

    payment = _annuity_payment(P, rate_bps, term_months) if kind == "annuity" else 0
    parts = split(P, term_months) if kind == "differentiated" else []

    rows = []
    balance = P
    for i in range(1, term_months + 1):
        interest = _interest(balance, rate_bps)
        if i == term_months:  # дөңгелектеу айырмасы соңғы төлемге
            part = balance
        elif kind == "annuity":
            part = payment - interest
        else:
            part = parts[i - 1]
        balance -= part
        rows.append(
            (
                _add_months(start_date, i),
                Money(part, cur),
                Money(interest, cur),
                Money(balance, cur),
            )
        )
    return rows