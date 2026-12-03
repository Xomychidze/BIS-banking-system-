"""ПУБЛИЧНЫЙ service-слой core. Единственная точка входа для lending и других модулей
(import-linter запрещает им импортировать остальное из apps.core).
"""
from dataclasses import dataclass
from uuid import UUID

from py_common.money import Money

from ..models import Account, AccountKind, IdempotencyRecord  # noqa: F401  (для @idempotent в lending)
from . import ledger
from .identity_client import require_kyc  # noqa: F401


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
    amount: Money  # знак: плюс это зачисление, минус это списание; сумма по валюте равна 0


def open_account(owner_id: UUID, currency: str) -> AccountRef:
    account = ledger.open_account(owner_id, currency)
    return AccountRef(account.id, account.owner_id, account.currency)


def post_entry(postings: list[Posting], description: str, idempotency_key: str) -> JournalEntryRef:
    """Провести запись ledger (для кредитов и депозитов). Вызывать внутри transaction.atomic()
    своей операции; идемпотентность обеспечивает вызывающий (UNIQUE на своём договоре/дате)."""
    from django.db import transaction

    from ..models import JournalEntryKind

    with transaction.atomic():
        ids = sorted({p.account_id for p in postings}, key=str)
        locked = {a.id: a for a in Account.objects.select_for_update().filter(id__in=ids).order_by("id")}
        pairs = []
        for p in postings:
            account = locked.get(p.account_id)
            if account is None:
                raise ValueError(f"account {p.account_id} not found")
            if account.currency != p.amount.currency:
                raise ValueError("currency mismatch")
            pairs.append((account, p.amount.amount_minor))
        entry = ledger.post_entry(kind=JournalEntryKind.TRANSFER, description=description, postings=pairs)
    return JournalEntryRef(entry.id)


def get_balance(account_id: UUID) -> Money:
    account = Account.objects.get(id=account_id)
    return Money(account.balance_minor, account.currency)


def system_account_id(currency: str) -> UUID:
    """Касса банка по валюте: сюда уходят проценты и погашения, отсюда выдаются кредиты."""
    from django.db import transaction

    with transaction.atomic():
        return ledger._system_account(currency).id  # noqa: SLF001


def get_customer_account(account_id: UUID, owner_id: UUID) -> AccountRef | None:
    """Счёт клиента, если он принадлежит owner_id (иначе None: чужое неотличимо от несуществующего)."""
    a = Account.objects.filter(id=account_id, owner_id=owner_id, kind=AccountKind.CUSTOMER).first()
    return AccountRef(a.id, a.owner_id, a.currency) if a else None


def deposits_account_id(currency: str) -> UUID:
    """Служебный счёт «Депозиты» по валюте (создаётся при первом использовании)."""
    from django.db import transaction

    with transaction.atomic():
        return ledger.deposits_account(currency).id


def service_account_id(kind: str, currency: str) -> UUID:
    """Служебный счёт по назначению: 'loans' | 'savings' | 'casino' (создаётся при первом использовании)."""
    from django.db import transaction

    owner, prefix = ledger.SERVICE_OWNERS[kind]
    with transaction.atomic():
        return ledger.service_account(owner, currency, prefix).id


def account_number(account_id: UUID) -> str | None:
    """Публичный номер счёта по id (для списков доверенных получателей) или None."""
    return Account.objects.filter(id=account_id, kind=AccountKind.CUSTOMER).values_list("number", flat=True).first()


def spent_last_24h(actor_id: UUID) -> int:
    """Сколько клиент отправил другим за 24 часа (KZT), для безопасного режима."""
    from . import safemode

    return safemode.spent_last_24h(actor_id)
