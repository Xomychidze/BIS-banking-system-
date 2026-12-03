"""HTTP целей. Контракт: openapi.yaml. Чужая цель = 404."""
import uuid
from datetime import date

from apps.core.services import public
from py_common.idempotency import idempotent
from py_common.problem import ProblemError
from rest_framework.response import Response
from rest_framework.views import APIView

from . import goals
from .models import Goal


def _m(v):
    return {"amount_minor": v, "currency": goals.CURRENCY}


def goal_out(g: Goal) -> dict:
    pct = g.saved_minor * 100 // g.target_minor
    return {"id": str(g.id), "title": g.title, "target": _m(g.target_minor), "saved": _m(g.saved_minor),
            "progress_percent": 100 if g.status == "done" else pct, "target_date": g.target_date.isoformat(),
            "status": g.status, "monthly_needed": _m(goals.monthly_needed(g)),
            "created_at": g.created_at.isoformat().replace("+00:00", "Z")}


def _body(request):
    if not isinstance(request.data, dict):
        raise goals._err("body", "ожидается JSON-объект")  # noqa: SLF001
    return request.data


def _money(body, field="amount"):
    a = body.get(field)
    if not isinstance(a, dict) or a.get("currency") != goals.CURRENCY:
        raise goals._err(field, "ожидается {amount_minor (целое), currency: KZT}")  # noqa: SLF001
    return a.get("amount_minor")


def _account_id(body):
    try:
        return uuid.UUID(str(body.get("account_id")))
    except ValueError:
        raise goals._err("account_id", "ожидается uuid") from None  # noqa: SLF001


class GoalListCreateView(APIView):
    def get(self, request):
        items = Goal.objects.filter(client_id=request.user.id).order_by("-created_at")[:100]
        return Response({"items": [goal_out(g) for g in items]})

    def post(self, request):
        body = _body(request)
        try:
            target_date = date.fromisoformat(str(body.get("target_date")))
        except ValueError:
            raise goals._err("target_date", "дата в формате ГГГГ-ММ-ДД") from None  # noqa: SLF001
        goal = goals.create_goal(client_id=request.user.id, title=body.get("title"),
                                 target_minor=_money(body, "target"), target_date=target_date)
        return Response(goal_out(goal), status=201)


class GoalDetailView(APIView):
    def get(self, request, goal_id):
        g = Goal.objects.filter(id=goal_id, client_id=request.user.id).first()
        if g is None:
            raise ProblemError("not_found", "Цель не найдена", 404)
        return Response(goal_out(g))


class GoalDepositView(APIView):
    @idempotent(public.IdempotencyRecord)
    def post(self, request, goal_id):
        body = _body(request)
        g = goals.deposit(client_id=request.user.id, goal_id=goal_id, account_id=_account_id(body), amount_minor=_money(body))
        return Response(goal_out(g), status=200)


class GoalWithdrawView(APIView):
    @idempotent(public.IdempotencyRecord)
    def post(self, request, goal_id):
        body = _body(request)
        g = goals.withdraw(client_id=request.user.id, goal_id=goal_id, account_id=_account_id(body), amount_minor=_money(body))
        return Response(goal_out(g), status=200)
