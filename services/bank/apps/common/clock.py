"""Банковское время. Везде, где время влияет на деньги (проценты, сроки), используем только его."""
from datetime import date, datetime, timedelta

from django.utils import timezone

from .models import DemoClock


def _offset() -> int:
    row = DemoClock.objects.filter(id=1).values_list("offset_seconds", flat=True).first()
    return row or 0


def bank_now() -> datetime:
    """Текущее банковское время (UTC, с часовым поясом)."""
    return timezone.now() + timedelta(seconds=_offset())


def bank_today() -> date:
    return bank_now().date()
