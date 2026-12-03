"""Кредиты: расчёт «что если», выдача, платежи. Деньги двигаются только через public API core.

Учёт: служебный счёт «Кредиты» (LOANS) хранит непогашенный основной долг (по нему сверка).
Выдача P:    клиент +P, LOANS +P, касса -2P.
Платёж p+i:  клиент -(p+i), LOANS -p, касса +(2p+i). Итого по кассе после погашения: +проценты.
"""
from uuid import UUID

from apps.common.clock import bank_now
from apps.core.services import public
from django.db import transaction
from py_common.audit import write_audit
from py_common.money import Money
from py_common.problem import ProblemError

from .models import Loan, LoanPayment, LoanStatus
from .schedule import build_schedule
from .scoring import RULES_VERSION, score_application

CURRENCY = "KZT"
MIN_AMOUNT, MAX_AMOUNT = 10_000_00, 5_000_000_00
MIN_TERM, MAX_TERM = 1, 60
RATE_TABLE = ((12, 1800), (36, 2000), (60, 2200))  # (до скольких месяцев, ставка в б.п.)
KINDS = ("annuity", "differentiated")

REASON_TEXT = {
    "no_income": "Нет подтверждённого дохода",
    "underage": "Кредиты доступны с 18 лет",
    "very_high_debt_load": "Обязательные платежи съедают больше 70% дохода",
    "high_debt_load": "Обязательные платежи больше 50% дохода",
    "installment_too_large": "Платёж по кредиту больше 40% дохода",
    "age_out_of_range": "Возраст вне рекомендуемого диапазона 21-60",
}
DECISION_TEXT = {"approve": "Одобрено", "manual": "Нужна проверка оператора", "reject": "Отказ"}


def rate_for_term(term_months: int) -> int:
    for upto, bps in RATE_TABLE:
        if term_months <= upto:
            return bps
    raise ValueError("term out of range")


def _err(field, message):
    return ProblemError("validation_error", "Ошибка валидации", 422, errors=[{"field": field, "message": message}])


def _int(value, field, lo, hi, label):
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise _err(field, label)
    return value


def parse_terms(body: dict) -> dict:
    """Общая проверка полей для quote и выдачи."""
    amount = _int(body.get("amount_minor"), "amount_minor", MIN_AMOUNT, MAX_AMOUNT, "сумма от 10 000 до 5 000 000 ₸")
    term = _int(body.get("term_months"), "term_months", MIN_TERM, MAX_TERM, "срок от 1 до 60 месяцев")
    income = _int(body.get("income_minor"), "income_minor", 1, 10**13, "доход в тиынах, больше 0")
    obligations = _int(body.get("obligations_minor", 0), "obligations_minor", 0, 10**13, "обязательные платежи в тиынах, 0 и больше")
    age = _int(body.get("age", 30), "age", 14, 120, "возраст целым числом")
    kind = body.get("kind", "annuity")
    if kind not in KINDS:
        raise _err("kind", "annuity или differentiated")
    return dict(amount=amount, term=term, income=income, obligations=obligations, age=age, kind=kind)


def quote(t: dict, start=None) -> dict:
    """Чистый расчёт без записи в БД: решение, ставка, график. Дата начала по демо-часам."""
    score, decision, reasons = score_application(t["income"], t["obligations"], t["amount"], t["term"], t["age"])
    rate = rate_for_term(t["term"])
    start = start or bank_now().date()
    rows = build_schedule(Money(t["amount"], CURRENCY), rate, t["term"], start, t["kind"])
    schedule = [
        {"number": i, "due_date": due.isoformat(),
         "principal": {"amount_minor": p.amount_minor, "currency": CURRENCY},
         "interest": {"amount_minor": it.amount_minor, "currency": CURRENCY},
         "payment": {"amount_minor": p.amount_minor + it.amount_minor, "currency": CURRENCY},
         "balance": {"amount_minor": bal.amount_minor, "currency": CURRENCY}}
        for i, (due, p, it, bal) in enumerate(rows, start=1)
    ]
    total_interest = sum(r[2].amount_minor for r in rows)
    return {
        "decision": decision, "decision_text": DECISION_TEXT[decision], "score": score, "rules_version": RULES_VERSION,
        "reasons": [{"code": c, "text": REASON_TEXT.get(c, c)} for c in reasons],
        "rate_bps": rate, "term_months": t["term"], "kind": t["kind"],
        "amount": {"amount_minor": t["amount"], "currency": CURRENCY},
        "first_payment": schedule[0]["payment"],
        "total_interest": {"amount_minor": total_interest, "currency": CURRENCY},
        "total_to_pay": {"amount_minor": t["amount"] + total_interest, "currency": CURRENCY},
        "schedule": schedule,
    }, rows



def refresh_overdue(loan: Loan) -> None:
    """Просрочка по демо-часам: неоплаченные платежи с прошедшей датой получают статус overdue."""
    today = bank_now().date()
    late = LoanPayment.objects.filter(loan=loan, status="pending", due_date__lt=today)
    if late.exists():
        late.update(status="overdue")
    if loan.status == LoanStatus.ACTIVE and LoanPayment.objects.filter(loan=loan, status="overdue").exists():
        loan.status = LoanStatus.OVERDUE
        loan.save(update_fields=["status"])


def create_loan(*, owner_id: UUID, account_id: UUID, terms: dict) -> Loan:
    q, rows = quote(terms)
    if q["decision"] != "approve":
        raise ProblemError("loan_not_approved", "Кредит не одобрен", 422,
                           detail="; ".join(r["text"] for r in q["reasons"]) or q["decision_text"],
                           errors=[{"field": r["code"], "message": r["text"]} for r in q["reasons"]])
    amount = terms["amount"]
    with transaction.atomic():
        account = public.get_customer_account(account_id, owner_id)
        if account is None:
            raise ProblemError("account_not_found", "Счёт не найден", 404)
        if account.currency != CURRENCY:
            raise ProblemError("currency_mismatch", "Кредит выдаётся на счёт в KZT", 422)
        loan = Loan(client_id=owner_id, account_id=account_id, currency=CURRENCY, amount_minor=amount,
                    rate_bps=q["rate_bps"], term_months=terms["term"], issued_at=bank_now())
        try:
            with transaction.atomic():
                loan.save(force_insert=True)
        except Exception as exc:  # noqa: BLE001
            if "loans_limit" in str(exc):
                raise ProblemError("limit_exceeded", "Не больше 3 активных кредитов", 422) from None
            raise
        LoanPayment.objects.bulk_create([
            LoanPayment(loan=loan, number=i, due_date=due, principal_minor=p.amount_minor, interest_minor=it.amount_minor)
            for i, (due, p, it, _bal) in enumerate(rows, start=1)
        ])
        loans_acc = public.service_account_id("loans", CURRENCY)
        cash = public.system_account_id(CURRENCY)
        public.post_entry(
            [public.Posting(account_id, Money(amount, CURRENCY)),
             public.Posting(loans_acc, Money(amount, CURRENCY)),
             public.Posting(cash, Money(-2 * amount, CURRENCY))],
            f"Выдача кредита {loan.id}", f"loan-issue-{loan.id}",
        )
        write_audit(str(owner_id), "loan.issue", ("loan", str(loan.id)),
                    {"amount_minor": amount, "term_months": terms["term"], "rate_bps": q["rate_bps"], "score": q["score"]})
    return loan


def repay(*, owner_id: UUID, loan_id: UUID) -> tuple[Loan, LoanPayment]:
    """Платёж по графику: первый неоплаченный. Последний платёж закрывает кредит."""
    with transaction.atomic():
        loan = Loan.objects.select_for_update().filter(id=loan_id, client_id=owner_id).first()
        if loan is None:
            raise ProblemError("not_found", "Кредит не найден", 404)
        if loan.status == LoanStatus.PAID:
            raise ProblemError("conflict", "Кредит уже погашен", 409)
        refresh_overdue(loan)
        pay = LoanPayment.objects.select_for_update().filter(loan=loan).exclude(status="paid").order_by("number").first()
        if pay is None:
            raise ProblemError("conflict", "Нет платежей к оплате", 409)
        p, i = pay.principal_minor, pay.interest_minor
        cash = public.system_account_id(CURRENCY)
        loans_acc = public.service_account_id("loans", CURRENCY)
        public.post_entry(
            [public.Posting(UUID(str(loan.account_id)), Money(-(p + i), CURRENCY)),
             public.Posting(loans_acc, Money(-p, CURRENCY)),
             public.Posting(cash, Money(2 * p + i, CURRENCY))],
            f"Платёж {pay.number} по кредиту {loan.id}", f"loan-pay-{loan.id}-{pay.number}",
        )
        pay.status, pay.paid_at = "paid", bank_now()
        pay.save(update_fields=["status", "paid_at"])
        left = LoanPayment.objects.filter(loan=loan).exclude(status="paid").exists()
        if not left:
            loan.status = LoanStatus.PAID
        elif not LoanPayment.objects.filter(loan=loan, status="overdue").exists():
            loan.status = LoanStatus.ACTIVE
        loan.save(update_fields=["status"])
        write_audit(str(owner_id), "loan.repay", ("loan", str(loan.id)),
                    {"payment": pay.number, "principal_minor": p, "interest_minor": i, "closed": not left})
    return loan, pay
