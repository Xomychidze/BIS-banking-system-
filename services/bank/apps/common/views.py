"""Демо-часы: GET для всех вошедших, перемотка только для сотрудников."""
from django.db import transaction
from django.utils import timezone
from py_common.audit import write_audit
from py_common.drf_auth import JWTAuthentication, has_role
from py_common.problem import ProblemError
from rest_framework.response import Response
from rest_framework.views import APIView

from .clock import bank_now
from .models import DemoClock

MAX_STEP_DAYS = 366


def clock_out() -> dict:
    offset = DemoClock.objects.filter(id=1).values_list("offset_seconds", flat=True).first() or 0
    return {
        "now": bank_now().isoformat(),
        "real_now": timezone.now().isoformat(),
        "offset_days": offset // 86400,
        "offset_seconds": offset,
    }


class ClockView(APIView):
    authentication_classes = [JWTAuthentication]

    def get(self, request):
        return Response(clock_out())


class ClockAdvanceView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [has_role("operator", "admin")]

    def post(self, request):
        days = request.data.get("days") if isinstance(request.data, dict) else None
        if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= MAX_STEP_DAYS:
            raise ProblemError("validation_error", "Ошибка валидации", 422,
                               errors=[{"field": "days", "message": f"целое число от 1 до {MAX_STEP_DAYS}"}])
        with transaction.atomic():
            clock, _ = DemoClock.objects.select_for_update().get_or_create(id=1)
            new_offset = clock.offset_seconds + days * 86400
            if new_offset > 10 * 366 * 86400:
                raise ProblemError("limit_exceeded", "Слишком далеко вперёд", 422,
                                   detail="Сначала сбросьте демо-часы")
            clock.offset_seconds, clock.updated_by = new_offset, request.user.id
            clock.save()
            write_audit(str(request.user.id), "demo_clock.advance", ("demo_clock", "1"),
                        {"days": days, "offset_days": new_offset // 86400})
        return Response(clock_out())


class ClockResetView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [has_role("operator", "admin")]

    def post(self, request):
        with transaction.atomic():
            clock, _ = DemoClock.objects.select_for_update().get_or_create(id=1)
            clock.offset_seconds, clock.updated_by = 0, request.user.id
            clock.save()
            write_audit(str(request.user.id), "demo_clock.reset", ("demo_clock", "1"), {})
        return Response(clock_out())
