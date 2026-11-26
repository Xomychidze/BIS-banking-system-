import uuid

from django.db import models
from django.db.models import Q

MAX_ACTIVE_DEPOSITS = 5


class DepositStatus(models.TextChoices):
    ACTIVE = "active"
    CLOSED = "closed"


class Deposit(models.Model):
    """Вклад. Деньги лежат на служебном счёте «Депозиты» (ledger), здесь только условия договора.
    Правила дублируются в БД (см. миграцию 0001_deposits): CHECK, лимит 5 активных, права роли приложения."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner_id = models.UUIDField(db_index=True)
    account_id = models.UUIDField()  # счёт клиента, с которого открыт и на который вернётся вклад (FK в SQL)
    currency = models.CharField(max_length=3)
    amount_minor = models.BigIntegerField()
    rate_bps = models.IntegerField()
    term_days = models.IntegerField()
    opened_at = models.DateTimeField()  # банковское время (демо-часы)
    status = models.CharField(max_length=6, choices=DepositStatus.choices, default=DepositStatus.ACTIVE)
    closed_at = models.DateTimeField(null=True, blank=True)
    payout_minor = models.BigIntegerField(null=True, blank=True)  # сколько вернули клиенту при закрытии
    created_at = models.DateTimeField(auto_now_add=True)  # реальное время

    class Meta:
        db_table = "deposits"
        constraints = [
            models.CheckConstraint(condition=Q(amount_minor__gt=0), name="deposits_amount_positive"),
            models.CheckConstraint(condition=Q(rate_bps__gte=0, rate_bps__lte=10000), name="deposits_rate_range"),
            models.CheckConstraint(condition=Q(term_days__gt=0), name="deposits_term_positive"),
            models.CheckConstraint(condition=Q(status__in=["active", "closed"]), name="deposits_status_valid"),
            models.CheckConstraint(
                condition=(Q(status="active", closed_at__isnull=True, payout_minor__isnull=True)
                           | Q(status="closed", closed_at__isnull=False, payout_minor__isnull=False)),
                name="deposits_closed_consistent",
            ),
            models.CheckConstraint(condition=Q(payout_minor__isnull=True) | Q(payout_minor__gte=0), name="deposits_payout_nonneg"),
        ]
