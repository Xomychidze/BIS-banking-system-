"""ПУБЛИЧНЫЙ service-слой core. Единственная точка входа для lending и других модулей.
Сейчас это заглушки: сигнатуры зафиксированы, реализацию пишет Тимур.
Пока тела бросают NotImplementedError, используйте моки в тестах."""
from dataclasses import dataclass
from uuid import UUID

from py_common.money import Money


@dataclass(frozen=True)
class AccountRef:
    id: UUID
    owner_id: UUID
    currency: str


@dataclass(frozen=True)
class JournalEntryRef:
    id: UUID


@dataclass(frozen=True)
class TransferRef:
    id: UUID
    status: str  # completed | flagged | rejected


@dataclass(frozen=True)
class Posting:
    account_id: UUID
    amount: Money  # знак: плюс это кредит счёта, минус это дебет; сумма по валюте равна 0


def open_account(owner_id: UUID, currency: str) -> AccountRef:
    raise NotImplementedError


def post_entry(postings: list[Posting], description: str, idempotency_key: str) -> JournalEntryRef:
    """Провести запись ledger. Сумма проводок по каждой валюте должна быть 0."""
    raise NotImplementedError


def transfer(from_id: UUID, to_id: UUID, money: Money, idempotency_key: str) -> TransferRef:
    raise NotImplementedError


def get_balance(account_id: UUID) -> Money:
    raise NotImplementedError
