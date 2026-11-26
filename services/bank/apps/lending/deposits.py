"""Бизнес-логика депозитов. Деньги двигаются только через public API core (проводки ledger)."""
from datetime import timedelta
from uuid import UUID

from apps.common.clock import bank_now
from apps.core.services import public
from django.db import transaction
from py_common.audit import write_audit
from py_common.money import Money
from py_common.problem import ProblemError

from .accruals import accrued_total_minor
from .models import MAX_ACTIVE_DEPOSITS, Deposit, DepositStatus

MIN_TERM_DAYS, MAX_TERM_DAYS = 30, 365
MIN_AMOUNT_MINOR, MAX_AMOUNT_MINOR = 1_000_00, 10_000_000_00  # 1 000 ₸ .. 10 млн ₸ (в minor units)

# (до скольких дней включительно, ставка в б.п.). Ставку выбирает банк, не клиент.
RATE_TABLE = ((89, 800), (179, 1000), (365, 1200))


def rate_for_term(term_days: int) -> int:
    for upto, bps in RATE_TABLE:
        if term_days <= upto:
            return bps
    raise ValueError("term out of range")


def _err(code, title, status=422, field=None, message=None):
    return ProblemError(code, title, status, errors=[{"field": field, "message": message}] if field else None)


def elapsed_days(d: Deposit, now=None) -> int:
    return max(0, ((now or bank_now()) - d.opened_at).days)


def accrued_minor(d: Deposit, now=None) -> int:
    """Проценты, накопленные к текущему банковскому времени (не больше, чем за срок вклада)."""
    return accrued_total_minor(d.amount_minor, d.rate_bps, min(elapsed_days(d, now), d.term_days))


def full_term_interest(d: Deposit) -> int:
    return accrued_total_minor(d.amount_minor, d.rate_bps, d.term_days)


def open_deposit(*, owner_id: UUID, account_id: UUID, amount_minor: int, currency: str, term_days: int) -> Deposit:
    """Открыть вклад: проводка «счёт клиента -> Депозиты» и строка deposits в одной транзакции."""
    if isinstance(term_days, bool) or not isinstance(term_days, int) or not MIN_TERM_DAYS <= term_days <= MAX_TERM_DAYS:
        raise _err("validation_error", "Ошибка валидации", field="term_days",
                   message=f"целое число от {MIN_TERM_DAYS} до {MAX_TERM_DAYS}")
    if not MIN_AMOUNT_MINOR <= amount_minor <= MAX_AMOUNT_MINOR:
        raise _err("validation_error", "Ошибка валидации", field="amount.amount_minor",
                   message="сумма вклада от 1 000 до 10 000 000 в основных единицах")
    with transaction.atomic():
        account = public.get_customer_account(account_id, owner_id)
        if account is None:
            raise ProblemError("account_not_found", "Счёт не найден", 404)
        if account.currency != currency:
            raise ProblemError("currency_mismatch", "Валюта суммы не совпадает с валютой счёта", 422)
        deposits_acc = public.deposits_account_id(currency)
        deposit = Deposit(owner_id=owner_id, account_id=account_id, currency=currency, amount_minor=amount_minor,
                          rate_bps=rate_for_term(term_days), term_days=term_days, opened_at=bank_now())
        try:  # лимит 5 активных проверяет триггер БД; здесь переводим его ошибку в понятный код
            with transaction.atomic():
                deposit.save(force_insert=True)
        except Exception as exc:  # noqa: BLE001
            if "deposits_limit" in str(exc):
                raise ProblemError("limit_exceeded", f"Не больше {MAX_ACTIVE_DEPOSITS} активных вкладов", 422) from None
            raise
        public.post_entry(
            [public.Posting(account_id, Money(-amount_minor, currency)),
             public.Posting(deposits_acc, Money(amount_minor, currency))],
            f"Открытие вклада {deposit.id}", f"deposit-open-{deposit.id}",
        )
        write_audit(str(owner_id), "deposit.open", ("deposit", str(deposit.id)),
                    {"amount_minor": amount_minor, "currency": currency, "term_days": term_days,
                     "rate_bps": deposit.rate_bps})
    return deposit


def close_deposit(*, owner_id: UUID, deposit_id: UUID) -> Deposit:
    """Закрыть вклад. Срок вышел: вклад и проценты за весь срок. Раньше срока: только вклад, без процентов."""
    with transaction.atomic():
        d = Deposit.objects.select_for_update().filter(id=deposit_id, owner_id=owner_id).first()
        if d is None:
            raise ProblemError("not_found", "Вклад не найден", 404)
        if d.status != DepositStatus.ACTIVE:
            raise ProblemError("conflict", "Вклад уже закрыт", 409)
        now = bank_now()
        matured = now >= d.opened_at + timedelta(days=d.term_days)
        interest = full_term_interest(d) if matured else 0
        deposits_acc = public.deposits_account_id(d.currency)
        cash = public.system_account_id(d.currency)
        postings = [public.Posting(deposits_acc, Money(-d.amount_minor, d.currency)),
                    public.Posting(UUID(str(d.account_id)), Money(d.amount_minor + interest, d.currency))]
        if interest:
            postings.append(public.Posting(cash, Money(-interest, d.currency)))
        public.post_entry(postings, f"Закрытие вклада {d.id}", f"deposit-close-{d.id}")
        d.status, d.closed_at, d.payout_minor = DepositStatus.CLOSED, now, d.amount_minor + interest
        d.save(update_fields=["status", "closed_at", "payout_minor"])
        write_audit(str(owner_id), "deposit.close", ("deposit", str(d.id)),
                    {"payout_minor": d.payout_minor, "interest_minor": interest, "early": not matured})
    return d
