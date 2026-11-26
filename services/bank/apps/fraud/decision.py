"""Контракт антифрода (Алибек). Чистые функции, в БД не ходят.
Порог: allow до 39, flag до 79, deny с 80."""
from dataclasses import dataclass, field
from datetime import datetime

from py_common.money import Money

from .rules import ALL_RULES

RULES_VERSION = "v1"
FLAG_FROM, DENY_FROM = 40, 80


@dataclass(frozen=True)
class FraudContext:
    amount: Money
    sender_account_age_days: int
    transfers_last_10min: int
    transfers_last_24h: int
    amount_sum_last_24h_minor: int  # в валюте amount
    recipient_is_new: bool
    occurred_at: datetime  # UTC


@dataclass(frozen=True)
class Decision:
    action: str  # allow | flag | deny
    score: int
    rules_version: str
    reasons: list[str] = field(default_factory=list)  # только для бэк-офиса


def evaluate(ctx: FraudContext) -> Decision:
    """Складывает баллы правил. allow < 40, flag (задержать) 40..79, deny >= 80."""
    results = [r for rule in ALL_RULES if (r := rule(ctx)) is not None]
    score = min(100, sum(r.score for r in results))
    action = "deny" if score >= DENY_FROM else "flag" if score >= FLAG_FROM else "allow"
    return Decision(action, score, RULES_VERSION, [r.code for r in results])


def explain(code: str) -> str:
    """Понятный клиенту текст по коду причины."""
    return EXPLANATIONS.get(code, code)


EXPLANATIONS = {
    "amount_very_high": "Сумма перевода выше максимального порога",
    "amount_high": "Крупная сумма перевода",
    "velocity_10min": "Слишком много переводов за 10 минут",
    "daily_sum": "Сумма переводов за сутки выше лимита",
    "new_recipient_large": "Первый крупный перевод новому получателю",
    "new_account": "Счёт отправителя открыт менее суток назад",
}
