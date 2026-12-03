"""HTTP кредитов. Контракт: openapi.yaml. Чужой кредит = 404."""
import uuid
from datetime import UTC

from apps.core.services import public
from py_common.idempotency import idempotent
from py_common.problem import ProblemError
from rest_framework.response import Response
from rest_framework.views import APIView

from . import loans
from .models import Loan, LoanPayment, LoanStatus


def _iso(moment) -> str:
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _m(v):
    return {"amount_minor": v, "currency": loans.CURRENCY}


def loan_out(loan: Loan, with_payments=False) -> dict:
    pays = list(LoanPayment.objects.filter(loan=loan).order_by("number"))
    unpaid = [p for p in pays if p.status != "paid"]
    nxt = unpaid[0] if unpaid else None
    out = {
        "id": str(loan.id), "account_id": str(loan.account_id), "amount": _m(loan.amount_minor),
        "rate_bps": loan.rate_bps, "term_months": loan.term_months, "issued_at": _iso(loan.issued_at),
        "status": loan.status,
        "outstanding_principal": _m(sum(p.principal_minor for p in unpaid)),
        "next_payment": ({"number": nxt.number, "due_date": nxt.due_date.isoformat(),
                          "amount": _m(nxt.principal_minor + nxt.interest_minor), "status": nxt.status} if nxt else None),
        "paid_count": len(pays) - len(unpaid), "payments_total": len(pays),
    }
    if with_payments:
        out["payments"] = [{"number": p.number, "due_date": p.due_date.isoformat(), "status": p.status,
                            "principal": _m(p.principal_minor), "interest": _m(p.interest_minor),
                            "payment": _m(p.principal_minor + p.interest_minor),
                            "paid_at": _iso(p.paid_at) if p.paid_at else None} for p in pays]
    return out


def _body(request):
    if not isinstance(request.data, dict):
        raise loans._err("body", "ожидается JSON-объект")  # noqa: SLF001
    return request.data


class LoanQuoteView(APIView):
    """«Что если»: расчёт без записи. Ползунки на фронте дёргают этот запрос."""

    def post(self, request):
        result, _ = loans.quote(loans.parse_terms(_body(request)))
        return Response(result)


class LoanListCreateView(APIView):
    def get(self, request):
        items = Loan.objects.filter(client_id=request.user.id).order_by("-created_at")[:50]
        for loan in items:
            loans.refresh_overdue(loan)
        return Response({"items": [loan_out(loan) for loan in items]})

    @idempotent(public.IdempotencyRecord)
    def post(self, request):
        body = _body(request)
        try:
            account_id = uuid.UUID(str(body.get("account_id")))
        except ValueError:
            raise loans._err("account_id", "ожидается uuid") from None  # noqa: SLF001
        terms = loans.parse_terms(body)
        public.require_kyc(request.user.id)
        loan = loans.create_loan(owner_id=request.user.id, account_id=account_id, terms=terms)
        return Response(loan_out(loan, with_payments=True), status=201)


class LoanDetailView(APIView):
    def get(self, request, loan_id):
        loan = Loan.objects.filter(id=loan_id, client_id=request.user.id).first()
        if loan is None:
            raise ProblemError("not_found", "Кредит не найден", 404)
        if loan.status != LoanStatus.PAID:
            loans.refresh_overdue(loan)
        return Response(loan_out(loan, with_payments=True))


class LoanRepayView(APIView):
    @idempotent(public.IdempotencyRecord)
    def post(self, request, loan_id):
        loan, _pay = loans.repay(owner_id=request.user.id, loan_id=loan_id)
        return Response(loan_out(loan, with_payments=True), status=200)
