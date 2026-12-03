from django.apps import apps as django_apps
from django.db import transaction
from django.utils import timezone
from py_common.audit import write_audit
from py_common.drf_auth import JWTAuthentication, has_role
from py_common.problem import ProblemError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Account, AccountKind, AccountStatus, Card, CardStatus, FraudCase, FraudCaseStatus
from .services import ledger
from .views import _iso, account_out, card_out


class ClientAccountsView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [has_role("operator", "admin")]

    def get(self, request, user_id):
        accounts = Account.objects.filter(
            owner_id=user_id,
            kind=AccountKind.CUSTOMER,
        ).order_by("created_at", "id")

        cards = Card.objects.filter(
            owner_id=user_id,
            account__owner_id=user_id,
            account__kind=AccountKind.CUSTOMER,
        ).order_by("created_at", "id")

        return Response({
            "accounts": [account_out(a) for a in accounts],
            "cards": [card_out(c) for c in cards],
        })


class AccountCloseView(APIView):
    """Оператор закрывает счёт клиента. Строку не удаляем (REVOKE DELETE в БД): только статус closed."""
    authentication_classes = [JWTAuthentication]
    permission_classes = [has_role("operator", "admin")]

    def post(self, request, account_id):
        reason = request.data.get("reason", "") if isinstance(request.data, dict) else ""
        if not isinstance(reason, str) or len(reason) > 255:
            raise ProblemError("validation_error", "Ошибка валидации", 422,
                               errors=[{"field": "reason", "message": "строка до 255 символов"}])
        with transaction.atomic():
            account = Account.objects.select_for_update().filter(id=account_id, kind=AccountKind.CUSTOMER).first()
            if account is None:
                raise ProblemError("account_not_found", "Счёт не найден", 404)
            if account.status == AccountStatus.CLOSED:
                raise ProblemError("conflict", "Счёт уже закрыт", 409)
            if account.balance_minor != 0 or account.hold_minor != 0:
                raise ProblemError("account_not_empty", "На счёте есть деньги или резерв", 409,
                                   detail="Сначала выведите остаток: баланс и резерв должны быть 0")
            # вклады живут в lending; модель берём через реестр, чтобы core не импортировал lending
            deposit = django_apps.get_model("lending", "Deposit")
            if deposit.objects.filter(account_id=account.id, status="active").exists():
                raise ProblemError("account_not_empty", "К счёту привязан активный вклад", 409,
                                   detail="Вклад вернёт деньги на этот счёт: сначала закройте вклад")
            closed_cards = Card.objects.filter(account=account).exclude(status=CardStatus.CLOSED).update(status=CardStatus.CLOSED)
            account.status = AccountStatus.CLOSED
            account.save(update_fields=["status"])
            write_audit(str(request.user.id), "account.close", ("account", str(account.id)),
                        {"owner_id": str(account.owner_id), "reason": reason.strip(), "cards_closed": closed_cards})
        return Response(account_out(account))


def case_out(c: FraudCase) -> dict:
    from apps.fraud.decision import explain

    return {
        "id": str(c.id),
        "status": c.status,
        "from_account_id": str(c.from_account_id),
        "to_account_id": str(c.to_account_id),
        "owner_id": str(c.created_by),
        "amount": {"amount_minor": c.amount_minor, "currency": c.currency},
        "comment": c.comment,
        "score": c.score,
        "reasons": [{"code": r, "message": explain(r)} for r in c.reasons],
        "transfer_id": str(c.transfer_id) if c.transfer_id else None,
        "decided_by": str(c.decided_by) if c.decided_by else None,
        "decision_note": c.decision_note,
        "created_at": _iso(c.created_at),
        "decided_at": _iso(c.decided_at) if c.decided_at else None,
    }


class FraudCaseListView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [has_role("operator", "admin")]

    def get(self, request):
        status = request.query_params.get("status", FraudCaseStatus.PENDING)
        if status not in FraudCaseStatus.values and status != "all":
            raise ProblemError("validation_error", "Ошибка валидации", 422,
                               errors=[{"field": "status", "message": "pending, released, rejected или all"}])
        qs = FraudCase.objects.all()
        if status != "all":
            qs = qs.filter(status=status)
        return Response({"items": [case_out(c) for c in qs.order_by("created_at")[:200]]})


class FraudCaseDecisionView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [has_role("operator", "admin")]

    def post(self, request, case_id, action):
        note = request.data.get("note", "") if isinstance(request.data, dict) else ""
        if not isinstance(note, str) or len(note) > 255:
            raise ProblemError("validation_error", "Ошибка валидации", 422,
                               errors=[{"field": "note", "message": "строка до 255 символов"}])
        with transaction.atomic():
            case = ledger.resolve_case(case_id=case_id, operator_id=request.user.id,
                                       release=action == "release", note=note)
        return Response(case_out(case))


# ---------- сверка и аудит (оператор/админ) ----------
INTEGRITY_TEXT = {
    "ledger_zero_sum_per_currency": "Сумма всех проводок по каждой валюте равна 0",
    "account_balance_equals_postings": "Баланс каждого счёта равен сумме его проводок",
    "hold_not_above_balance": "Резерв не больше баланса",
    "deposits_account_equals_active_deposits": "Счёт «Депозиты» равен сумме действующих вкладов",
    "loans_account_equals_outstanding_principal": "Счёт «Кредиты» равен непогашенному основному долгу",
    "savings_account_equals_active_goals": "Счёт «Копилки» равен накопленному по активным целям",
}


class IntegrityView(APIView):
    """Сверка всего банка одним запросом: функция БД bank_integrity_report()."""
    authentication_classes = [JWTAuthentication]
    permission_classes = [has_role("operator", "admin")]

    def get(self, request):
        from django.db import connection

        with connection.cursor() as cur:
            cur.execute("SELECT check_name, ok, diff_minor FROM bank_integrity_report()")
            rows = cur.fetchall()
        checks = [{"name": n, "text": INTEGRITY_TEXT.get(n, n), "ok": bool(ok), "diff_minor": int(diff)} for n, ok, diff in rows]
        return Response({"ok": all(c["ok"] for c in checks), "checked_at": _iso(timezone.now()), "checks": checks})


class AuditView(APIView):
    """Журнал действий: ?action=&actor=&from=&to=&limit=. Только чтение (в БД нет UPDATE/DELETE)."""
    authentication_classes = [JWTAuthentication]
    permission_classes = [has_role("operator", "admin")]

    def get(self, request):
        from datetime import UTC, date, datetime, time, timedelta

        from py_common.auditlog.models import AuditLog

        def bad(field, msg):
            return ProblemError("validation_error", "Ошибка валидации", 422, errors=[{"field": field, "message": msg}])

        qs = AuditLog.objects.all()
        p = request.query_params
        if p.get("action"):
            qs = qs.filter(action__startswith=p["action"][:64])
        if p.get("actor"):
            qs = qs.filter(actor=p["actor"][:128])
        try:
            if p.get("from"):
                qs = qs.filter(created_at__gte=datetime.combine(date.fromisoformat(p["from"]), time.min, tzinfo=UTC))
            if p.get("to"):
                qs = qs.filter(created_at__lt=datetime.combine(date.fromisoformat(p["to"]), time.min, tzinfo=UTC) + timedelta(days=1))
        except ValueError:
            raise bad("from", "даты в формате ГГГГ-ММ-ДД") from None
        try:
            limit = min(max(int(p.get("limit", 100)), 1), 500)
        except ValueError:
            raise bad("limit", "целое число от 1 до 500") from None
        items = [{"id": str(a.id), "created_at": _iso(a.created_at), "actor": a.actor, "action": a.action,
                  "object_type": a.object_type, "object_id": a.object_id, "details": a.details,
                  "correlation_id": a.correlation_id} for a in qs.order_by("-created_at")[:limit]]
        return Response({"items": items})
