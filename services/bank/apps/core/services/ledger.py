"""Ledger: счета, пополнение, переводы. Все деньги двигаются только через post_entry.

Баланс не пишем руками: его обновляет триггер Postgres при вставке проводки (см. миграцию 0002).
Блокировки: счета берём SELECT ... FOR UPDATE в порядке id, чтобы встречные переводы не создавали deadlock.
"""
import secrets
from uuid import UUID

from django.db import DatabaseError, IntegrityError, transaction
from py_common.audit import write_audit
from py_common.correlation import get_correlation_id
from py_common.money import CURRENCY_EXPONENT
from py_common.problem import ProblemError

from ..models import (
    CASINO_OWNER,
    DEPOSITS_OWNER,
    LOANS_OWNER,
    SAVINGS_OWNER,
    SYSTEM_OWNER,
    Account,
    AccountKind,
    AccountStatus,
    JournalEntry,
    JournalEntryKind,
    Posting,
    Transfer,
    TransferStatus,
)

MAX_ACCOUNTS_PER_USER = 5
MAX_TRANSFER_MINOR = 1_000_000_000_00  # 1 млрд в основных единицах: защита от опечаток
MAX_TOPUP_MINOR = 10_000_000_00        # 10 млн за операцию (демо)


def _problem(code, title, status=422, detail=None):
    return ProblemError(code, title, status, detail=detail)


def _new_number() -> str:
    for _ in range(20):
        number = "7" + "".join(secrets.choice("0123456789") for _ in range(15))
        if not Account.objects.filter(number=number).exists():
            return number
    raise RuntimeError("не удалось подобрать номер счёта")


def check_amount(amount_minor, currency, limit):
    if currency not in CURRENCY_EXPONENT:
        raise _problem("validation_error", "Неизвестная валюта")
    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or amount_minor <= 0:
        raise _problem("validation_error", "Сумма должна быть положительным целым")
    if amount_minor > limit:
        raise _problem("limit_exceeded", "Превышен лимит операции")


def open_account(owner_id: UUID, currency: str) -> Account:
    if currency not in CURRENCY_EXPONENT:
        raise _problem("validation_error", "Неизвестная валюта")
    with transaction.atomic():
        # Блокируем «пользователя» через его счета нельзя, поэтому лимит проверяем под advisory-локом
        _advisory_lock(owner_id)
        owned = Account.objects.filter(owner_id=owner_id, kind=AccountKind.CUSTOMER).exclude(
            status=AccountStatus.CLOSED
        )
        if owned.count() >= MAX_ACCOUNTS_PER_USER:
            raise _problem("limit_exceeded", f"Не больше {MAX_ACCOUNTS_PER_USER} счетов")
        account = Account.objects.create(owner_id=owner_id, currency=currency, number=_new_number())
        write_audit(str(owner_id), "account.open", ("account", str(account.id)), {"currency": currency})
    return account


def _advisory_lock(owner_id: UUID) -> None:
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [str(owner_id)])


def _system_account(currency: str) -> Account:
    """Касса банка: источник денег для пополнения. Создаётся при первом использовании."""
    acc = Account.objects.select_for_update().filter(owner_id=SYSTEM_OWNER, kind=AccountKind.SYSTEM, currency=currency).first()
    if acc:
        return acc
    try:
        with transaction.atomic():
            return Account.objects.create(
                owner_id=SYSTEM_OWNER, kind=AccountKind.SYSTEM, currency=currency, number=f"SYSTEM-{currency}"
            )
    except IntegrityError:  # параллельно создали
        return Account.objects.select_for_update().get(owner_id=SYSTEM_OWNER, kind=AccountKind.SYSTEM, currency=currency)


def deposits_account(currency: str) -> Account:
    """Служебный счёт «Депозиты»: на нём лежит сумма всех действующих вкладов (по нему делается сверка)."""
    where = dict(owner_id=DEPOSITS_OWNER, kind=AccountKind.SYSTEM, currency=currency)
    acc = Account.objects.select_for_update().filter(**where).first()
    if acc:
        return acc
    try:
        with transaction.atomic():
            return Account.objects.create(**where, number=f"DEPOSITS-{currency}")
    except IntegrityError:
        return Account.objects.select_for_update().get(**where)


def service_account(owner: UUID, currency: str, prefix: str) -> Account:
    """Служебный счёт (Кредиты, Копилки, Казино...) по владельцу и валюте. Создаётся при первом использовании."""
    where = dict(owner_id=owner, kind=AccountKind.SYSTEM, currency=currency)
    acc = Account.objects.select_for_update().filter(**where).first()
    if acc:
        return acc
    try:
        with transaction.atomic():
            return Account.objects.create(**where, number=f"{prefix}-{currency}")
    except IntegrityError:
        return Account.objects.select_for_update().get(**where)


SERVICE_OWNERS = {"loans": (LOANS_OWNER, "LOANS"), "savings": (SAVINGS_OWNER, "SAVINGS"), "casino": (CASINO_OWNER, "CASINO")}


def _map_db_error(exc: DatabaseError) -> ProblemError:
    """Ошибки триггеров ledger -> понятные бизнес-коды. Остальное пробрасываем как есть (будет 500)."""
    cause = exc.__cause__
    sqlstate = getattr(cause, "sqlstate", None)
    constraint = getattr(getattr(cause, "diag", None), "constraint_name", None)
    if constraint == "accounts_available_nonneg":
        return _problem("insufficient_funds", "Недостаточно средств", detail="Недостаточно средств на счёте")
    if sqlstate == "ZA001":
        return _problem("account_frozen", "Операции по счёту приостановлены")
    raise exc


def post_entry(*, kind, description, postings, created_by=None):
    """postings: список (Account, amount_minor со знаком). Проводит запись. Только внутри atomic."""
    from django.db import connection

    with connection.cursor() as cur:  # shared: запечатывание блока (chain.seal) ждёт завершения проводок
        cur.execute("SELECT pg_advisory_xact_lock_shared(8731001)")
    entry = JournalEntry.objects.create(
        kind=kind, description=description[:255], created_by=created_by, correlation_id=get_correlation_id() or ""
    )
    try:
        with transaction.atomic():
            for account, amount in sorted(postings, key=lambda p: str(p[0].id)):  # порядок блокировок
                Posting.objects.create(entry=entry, account=account, currency=account.currency, amount_minor=amount)
    except DatabaseError as exc:
        raise _map_db_error(exc) from None
    return entry


def topup(*, actor_id: UUID, account_id: UUID, amount_minor: int, currency: str, allow_foreign: bool) -> JournalEntry:
    """Демо-пополнение из кассы банка. allow_foreign=True только для сотрудников."""
    check_amount(amount_minor, currency, MAX_TOPUP_MINOR)
    with transaction.atomic():
        account = Account.objects.select_for_update().filter(id=account_id, kind=AccountKind.CUSTOMER).first()
        if account is None or (not allow_foreign and account.owner_id != actor_id):
            raise _problem("account_not_found", "Счёт не найден", 404)  # чужой счёт неотличим от несуществующего
        if account.currency != currency:
            raise _problem("currency_mismatch", "Валюта суммы не совпадает с валютой счёта")
        if account.status != AccountStatus.ACTIVE:
            raise _problem("account_frozen", "Операции по счёту приостановлены")
        bank = _system_account(currency)
        entry = post_entry(
            kind=JournalEntryKind.TOPUP, description="Пополнение счёта", created_by=actor_id,
            postings=[(bank, -amount_minor), (account, amount_minor)],
        )
        write_audit(str(actor_id), "account.topup", ("account", str(account.id)),
                    {"amount_minor": amount_minor, "currency": currency})
    return entry


def _validate_transfer(*, actor_id, from_id, to_id, amount_minor, currency):
    """Проверки перевода. Блокирует оба счёта и возвращает (src, dst)."""
    check_amount(amount_minor, currency, MAX_TRANSFER_MINOR)
    if from_id == to_id:
        raise _problem("validation_error", "Нельзя переводить на тот же счёт")
    locked = {a.id: a for a in Account.objects.select_for_update().filter(id__in=[from_id, to_id]).order_by("id")}
    src, dst = locked.get(from_id), locked.get(to_id)
    # Чужой счёт-источник = 404 (не раскрываем существование)
    if src is None or src.owner_id != actor_id or src.kind != AccountKind.CUSTOMER:
        raise _problem("account_not_found", "Счёт списания не найден", 404)
    if dst is None or dst.kind != AccountKind.CUSTOMER:
        raise _problem("account_not_found", "Счёт получателя не найден", 404)
    if src.status != AccountStatus.ACTIVE or dst.status != AccountStatus.ACTIVE:
        raise _problem("account_frozen", "Операции по счёту приостановлены")
    if not (src.currency == dst.currency == currency):
        raise _problem("currency_mismatch", "Валюты счетов и суммы должны совпадать")
    if src.balance_minor - src.hold_minor < amount_minor:
        raise _problem("insufficient_funds", "Недостаточно средств", detail="Недостаточно средств на счёте")
    return src, dst


def transfer(*, actor_id: UUID, from_id: UUID, to_id: UUID, amount_minor: int, currency: str,
             comment: str = "", to_description: str = "") -> Transfer:
    """Перевод между счетами одной валюты. Вызывать внутри atomic (его открывает @idempotent).
    Без антифрода: для клиентских переводов используйте submit_transfer."""
    src, dst = _validate_transfer(actor_id=actor_id, from_id=from_id, to_id=to_id,
                                  amount_minor=amount_minor, currency=currency)

    description = (comment or to_description or "Перевод")[:255]
    entry = post_entry(
        kind=JournalEntryKind.TRANSFER, description=description, created_by=actor_id,
        postings=[(src, -amount_minor), (dst, amount_minor)],
    )
    result = Transfer.objects.create(
        entry=entry, from_account=src, to_account=dst, amount_minor=amount_minor, currency=currency,
        status=TransferStatus.COMPLETED, comment=comment, created_by=actor_id,
    )
    write_audit(str(actor_id), "transfer.create", ("transfer", str(result.id)),
                {"amount_minor": amount_minor, "currency": currency, "to": str(dst.id)})
    return result


# ---------- антифрод ----------
def _fraud_context(src, dst, amount_minor, currency):
    from datetime import timedelta

    from django.db.models import Count, Sum
    from django.utils import timezone
    from py_common.money import Money

    from apps.fraud.decision import FraudContext

    from ..models import FraudCase, FraudCaseStatus

    now = timezone.now()  # окна считаем по реальному времени: created_at пишется им же
    mine = Transfer.objects.filter(from_account__owner_id=src.owner_id, from_account__currency=currency)
    pending = FraudCase.objects.filter(from_account__owner_id=src.owner_id, status=FraudCaseStatus.PENDING)
    last10 = mine.filter(created_at__gte=now - timedelta(minutes=10)).count() + \
        pending.filter(created_at__gte=now - timedelta(minutes=10)).count()
    day = mine.filter(created_at__gte=now - timedelta(hours=24)).aggregate(n=Count("id"), s=Sum("amount_minor"))
    day_pending = pending.filter(created_at__gte=now - timedelta(hours=24)).aggregate(n=Count("id"), s=Sum("amount_minor"))
    known = mine.filter(to_account=dst).exists()
    return FraudContext(
        amount=Money(amount_minor, currency),
        sender_account_age_days=(now - src.created_at).days,
        transfers_last_10min=last10,
        transfers_last_24h=(day["n"] or 0) + (day_pending["n"] or 0),
        amount_sum_last_24h_minor=(day["s"] or 0) + (day_pending["s"] or 0),
        recipient_is_new=not known,
        occurred_at=now,
    )


def submit_transfer(*, actor_id: UUID, from_id: UUID, to_id: UUID, amount_minor: int, currency: str,
                    comment: str = "", to_description: str = ""):
    """Перевод через антифрод. Возвращает ("completed", Transfer) или ("flagged", FraudCase).
    deny: бросает ProblemError(fraud_denied, 422), вызывающий сам решает, сохранять ли ответ."""
    from apps.fraud.decision import RULES_VERSION, evaluate

    from ..models import FraudCase

    src, dst = _validate_transfer(actor_id=actor_id, from_id=from_id, to_id=to_id,
                                  amount_minor=amount_minor, currency=currency)
    decision = evaluate(_fraud_context(src, dst, amount_minor, currency))
    if decision.action == "allow":
        return "completed", transfer(actor_id=actor_id, from_id=from_id, to_id=to_id, amount_minor=amount_minor,
                                     currency=currency, comment=comment, to_description=to_description)
    case = FraudCase.objects.create(
        from_account=src, to_account=dst, amount_minor=amount_minor, currency=currency, comment=comment,
        to_description=to_description, created_by=actor_id, score=decision.score, reasons=decision.reasons,
        rules_version=RULES_VERSION, status="rejected" if decision.action == "deny" else "pending",
    )
    if decision.action == "deny":
        write_audit(str(actor_id), "fraud.deny", ("fraud_case", str(case.id)),
                    {"amount_minor": amount_minor, "score": decision.score, "reasons": decision.reasons})
        return "denied", case
    Account.objects.filter(id=src.id).update(hold_minor=src.hold_minor + amount_minor)
    write_audit(str(actor_id), "fraud.hold", ("fraud_case", str(case.id)),
                {"amount_minor": amount_minor, "score": decision.score, "reasons": decision.reasons})
    return "flagged", case


def resolve_case(*, case_id: UUID, operator_id: UUID, release: bool, note: str = ""):
    """Решение оператора по задержанному переводу. release=True: выполнить перевод, False: отклонить."""
    from django.utils import timezone

    from ..models import FraudCase, FraudCaseStatus

    case = FraudCase.objects.select_for_update().filter(id=case_id).first()
    if case is None:
        raise _problem("not_found", "Случай не найден", 404)
    if case.status != FraudCaseStatus.PENDING:
        raise _problem("conflict", "Решение уже принято", 409)
    accounts = {a.id: a for a in Account.objects.select_for_update()
                .filter(id__in=[case.from_account_id, case.to_account_id]).order_by("id")}
    src = accounts[case.from_account_id]
    Account.objects.filter(id=src.id).update(hold_minor=max(0, src.hold_minor - case.amount_minor))  # снимаем резерв
    if release:
        case.transfer = transfer(actor_id=case.created_by, from_id=case.from_account_id, to_id=case.to_account_id,
                                 amount_minor=case.amount_minor, currency=case.currency, comment=case.comment,
                                 to_description=case.to_description)
        case.status = FraudCaseStatus.RELEASED
    else:
        case.status = FraudCaseStatus.REJECTED
    case.decided_by, case.decided_at, case.decision_note = operator_id, timezone.now(), note[:255]
    case.save()
    write_audit(str(operator_id), "fraud.release" if release else "fraud.reject", ("fraud_case", str(case.id)),
                {"amount_minor": case.amount_minor, "note": case.decision_note})
    return case
