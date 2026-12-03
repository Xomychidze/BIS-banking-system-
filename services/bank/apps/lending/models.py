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

MAX_TRUSTED_RECIPIENTS = 20


class SafeModeSettings(models.Model):
    """Безопасный режим клиента: дневной лимит (null = без лимита). Одна строка на клиента.
    Правила дублируются в БД (см. миграцию 0004_safe_mode_sql)."""

    client_id = models.UUIDField(primary_key=True)
    daily_limit_minor = models.BigIntegerField(null=True, blank=True)
    enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField()  # банковское время

    class Meta:
        db_table = "safe_mode_settings"
        constraints = [
            models.CheckConstraint(
                condition=Q(daily_limit_minor__isnull=True) | Q(daily_limit_minor__gt=0),
                name="safe_mode_limit_positive",
            ),
        ]


class TrustedRecipient(models.Model):
    """Доверенный получатель клиента (счёт). Не больше 20 на клиента, себя добавить нельзя (триггер в SQL)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_id = models.UUIDField()
    recipient_account_id = models.UUIDField()  # FK на accounts в SQL
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "trusted_recipients"
        constraints = [
            models.UniqueConstraint(fields=["client_id", "recipient_account_id"], name="trusted_recipients_pair_uniq"),
        ]
        


class LoanStatus(models.TextChoices):
    ACTIVE = "active"
    PAID = "paid"
    OVERDUE = "overdue"


class Loan(models.Model):
    """Кредит. Деньги идут через ledger, здесь условия договора.
    Правила дублируются в БД (см. миграцию 0006_loans_sql)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_id = models.UUIDField(db_index=True)
    account_id = models.UUIDField()  # счёт клиента (FK в SQL)
    currency = models.CharField(max_length=3)
    amount_minor = models.BigIntegerField()
    rate_bps = models.IntegerField()
    term_months = models.IntegerField()
    issued_at = models.DateTimeField()  # банковское время (демо-часы)
    status = models.CharField(max_length=7, choices=LoanStatus.choices, default=LoanStatus.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "loans"
        constraints = [
            models.CheckConstraint(condition=Q(amount_minor__gt=0), name="loans_amount_positive"),
            models.CheckConstraint(condition=Q(rate_bps__gte=0, rate_bps__lte=10000), name="loans_rate_range"),
            models.CheckConstraint(condition=Q(term_months__gte=1, term_months__lte=60), name="loans_term_range"),
            models.CheckConstraint(condition=Q(status__in=["active", "paid", "overdue"]), name="loans_status_valid"),
        ]


class LoanPayment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="payments", db_column="loan_id")
    number = models.IntegerField()
    due_date = models.DateField()  # срок платежа (банковская дата)
    principal_minor = models.BigIntegerField()
    interest_minor = models.BigIntegerField()
    status = models.CharField(max_length=7, default="pending")
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "loan_payments"
        constraints = [
            models.UniqueConstraint(fields=["loan", "number"], name="loan_payments_number_uniq"),
            models.CheckConstraint(condition=Q(number__gte=1), name="loan_payments_number_positive"),
            models.CheckConstraint(condition=Q(principal_minor__gte=0), name="loan_payments_principal_nonneg"),
            models.CheckConstraint(condition=Q(interest_minor__gte=0), name="loan_payments_interest_nonneg"),
            models.CheckConstraint(condition=Q(status__in=["pending", "paid", "overdue"]), name="loan_payments_status_valid"),
            models.CheckConstraint(
                condition=(Q(status="paid", paid_at__isnull=False) | (~Q(status="paid") & Q(paid_at__isnull=True))),
                name="loan_payments_paid_consistent",
            ),
        ]