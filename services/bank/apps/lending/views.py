"""HTTP депозитов. Контракт: openapi.yaml. Чужой вклад = 404."""
import uuid
from datetime import UTC, timedelta

from apps.common.clock import bank_now
from apps.core.services import public
from py_common.idempotency import idempotent
from py_common.money import CURRENCY_EXPONENT
from py_common.problem import ProblemError
from rest_framework.response import Response
from rest_framework.views import APIView

from . import deposits
from .models import Deposit, DepositStatus


def _validation(field, message):
    return ProblemError("validation_error", "Ошибка валидации", 422, errors=[{"field": field, "message": message}])


def _iso(moment) -> str:
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def deposit_out(d: Deposit, now=None) -> dict:
    now = now or bank_now()
    closed = d.status == DepositStatus.CLOSED
    matures_at = d.opened_at + timedelta(days=d.term_days)
    return {
        "id": str(d.id),
        "account_id": str(d.account_id),
        "amount": {"amount_minor": d.amount_minor, "currency": d.currency},
        "rate_bps": d.rate_bps,
        "term_days": d.term_days,
        "opened_at": _iso(d.opened_at),
        "matures_at": _iso(matures_at),
        "status": d.status,
        "days_elapsed": deposits.elapsed_days(d, now if not closed else d.closed_at),
        "accrued_interest": {"amount_minor": (d.payout_minor - d.amount_minor) if closed else deposits.accrued_minor(d, now),
                             "currency": d.currency},
        "expected_interest": {"amount_minor": deposits.full_term_interest(d), "currency": d.currency},
        "matured": now >= matures_at,
        "closed_at": _iso(d.closed_at) if d.closed_at else None,
        "payout": {"amount_minor": d.payout_minor, "currency": d.currency} if closed else None,
    }


class DepositListCreateView(APIView):
    def get(self, request):
        now = bank_now()
        items = Deposit.objects.filter(owner_id=request.user.id).order_by("-created_at")[:100]
        return Response({"items": [deposit_out(d, now) for d in items]})

    @idempotent(public.IdempotencyRecord)
    def post(self, request):
        body = request.data
        if not isinstance(body, dict):
            raise _validation("body", "ожидается JSON-объект")
        try:
            account_id = uuid.UUID(str(body.get("account_id")))
        except ValueError:
            raise _validation("account_id", "ожидается uuid") from None
        amount = body.get("amount")
        if not isinstance(amount, dict) or isinstance(amount.get("amount_minor"), bool) \
                or not isinstance(amount.get("amount_minor"), int) or amount.get("currency") not in CURRENCY_EXPONENT:
            raise _validation("amount", "ожидается объект {amount_minor (целое), currency}")
        public.require_kyc(request.user.id)
        d = deposits.open_deposit(owner_id=request.user.id, account_id=account_id,
                                  amount_minor=amount["amount_minor"], currency=amount["currency"],
                                  term_days=body.get("term_days"))
        return Response(deposit_out(d), status=201)


class DepositDetailView(APIView):
    def get(self, request, deposit_id):
        d = Deposit.objects.filter(id=deposit_id, owner_id=request.user.id).first()
        if d is None:
            raise ProblemError("not_found", "Вклад не найден", 404)
        return Response(deposit_out(d))


class DepositCloseView(APIView):
    @idempotent(public.IdempotencyRecord)
    def post(self, request, deposit_id):
        d = deposits.close_deposit(owner_id=request.user.id, deposit_id=deposit_id)
        return Response(deposit_out(d), status=200)
