from django.db import models
from django.db.models import Q


class DemoClock(models.Model):
    """Единственная строка (id=1): сдвиг «банковского времени» относительно реального.

    Нужна для демо: перемотал на 30 дней, проценты по депозиту выросли за секунду.
    Весь бизнес-код берёт время из apps.common.clock.bank_now(), а не из timezone.now().
    """

    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    offset_seconds = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "demo_clock"
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="demo_clock_single_row"),
            models.CheckConstraint(
                condition=Q(offset_seconds__gte=0) & Q(offset_seconds__lte=10 * 366 * 86400),
                name="demo_clock_offset_range",
            ),
        ]
