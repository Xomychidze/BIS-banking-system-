"""Контракт антифрода (Алибек). Чистые функции, в БД не ходят.
Порог: allow до 39, flag до 79, deny с 80."""
from dataclasses import dataclass, field
from datetime import datetime

from py_common.money import Money

RULES_VERSION = "v0"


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
    """ЗАГЛУШКА: всегда allow. Алибек реализует правила в rules.py."""
    return Decision("allow", 0, RULES_VERSION, [])
