"""График платежей (Алина)."""
from datetime import date

from py_common.money import Money


def build_schedule(principal: Money, rate_bps: int, term_months: int, start_date: date, kind: str):
    """kind: annuity | differentiated. Возвращает [(due_date, principal_part, interest_part, balance)]. ЗАГЛУШКА."""
    raise NotImplementedError
