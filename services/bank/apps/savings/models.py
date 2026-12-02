import uuid

from django.db import models
from django.db.models import F, Q

MAX_ACTIVE_GOALS = 10


class GoalStatus(models.TextChoices):
    ACTIVE = "active"
    DONE = "done"
    CANCELLED = "cancelled"


class Goal(models.Model):
    """Цель-копилка. Деньги лежат на служебном счёте «Копилки», здесь только цель и накопленное.
    Правила дублируются в БД (см. миграцию 0002_goals_sql)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=100)
    target_minor = models.BigIntegerField()
    saved_minor = models.BigIntegerField(default=0)
    target_date = models.DateField()
    status = models.CharField(max_length=9, choices=GoalStatus.choices, default=GoalStatus.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "goals"
        constraints = [
            models.CheckConstraint(condition=Q(target_minor__gt=0), name="goals_target_positive"),
            models.CheckConstraint(condition=Q(saved_minor__gte=0), name="goals_saved_nonneg"),
            models.CheckConstraint(condition=Q(saved_minor__lte=F("target_minor")), name="goals_saved_le_target"),
            models.CheckConstraint(condition=Q(status__in=["active", "done", "cancelled"]), name="goals_status_valid"),
        ]