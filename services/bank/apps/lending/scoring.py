"""Скоринг заявки (Алина). Правила версионируются."""
RULES_VERSION = "v0"


def score_application(income_minor: int, obligations_minor: int, amount_minor: int, term_months: int, age: int):
    """Возвращает (score, decision: approve|manual|reject, reasons). ЗАГЛУШКА."""
    raise NotImplementedError
