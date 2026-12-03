"""Модели ядра банка.

Главное правило: баланс счёта меняет ТОЛЬКО база данных, триггером при вставке проводки
(см. migrations/0002_ledger_sql.py). Приложение вставляет проводки и не пишет balance_minor.
"""
import uuid

from django.db import models
from django.db.models import F, Q

SYSTEM_OWNER = uuid.UUID(int=0)  # владелец служебных счетов (касса банка)
DEPOSITS_OWNER = uuid.UUID(int=1)  # владелец служебного счёта «Депозиты» (по нему сверка)
LOANS_OWNER = uuid.UUID(int=2)  # служебный счёт «Кредиты»: баланс = непогашенный основной долг
SAVINGS_OWNER = uuid.UUID(int=3)  # служебный счёт «Копилки»: баланс = накопленное по активным целям
CASINO_OWNER = uuid.UUID(int=4)  # счёт казино (банкролл), служебный


class AccountStatus(models.TextChoices):
    ACTIVE = "active"
    FROZEN = "frozen"
    CLOSED = "closed"


class AccountKind(models.TextChoices):
    CUSTOMER = "customer"
    SYSTEM = "system"  # касса банка: источник денег для пополнения, может уходить в минус


class Account(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner_id = models.UUIDField(db_index=True)  # id пользователя в identity (между базами FK нет)
    currency = models.CharField(max_length=3)
    kind = models.CharField(max_length=8, choices=AccountKind.choices, default=AccountKind.CUSTOMER)
    status = models.CharField(max_length=8, choices=AccountStatus.choices, default=AccountStatus.ACTIVE)
    number = models.CharField(max_length=20, unique=True)
    balance_minor = models.BigIntegerField(default=0)
    hold_minor = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "accounts"
        constraints = [
            # Овердрафт запрещён (у кассы банка можно уходить в минус)
            models.CheckConstraint(
                condition=Q(kind="system") | Q(balance_minor__gte=F("hold_minor")),
                name="accounts_available_nonneg",
            ),
            models.CheckConstraint(condition=Q(hold_minor__gte=0), name="accounts_hold_nonneg"),
            # Нужен для составного внешнего ключа проводки (account_id, currency)
            models.UniqueConstraint(fields=["id", "currency"], name="accounts_id_currency_uniq"),
        ]


class JournalEntryKind(models.TextChoices):
    TRANSFER = "transfer"
    TOPUP = "topup"


class JournalEntry(models.Model):
    """Одна бухгалтерская запись: набор проводок, сумма которых по каждой валюте равна 0."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=16, choices=JournalEntryKind.choices)
    description = models.CharField(max_length=255, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    correlation_id = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "journal_entries"


class Posting(models.Model):
    """Строка проводки. Неизменяема (триггер). balance_after_minor ставит триггер."""

    id = models.BigAutoField(primary_key=True)
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="postings")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="postings")
    currency = models.CharField(max_length=3)
    amount_minor = models.BigIntegerField()  # плюс = зачисление, минус = списание
    balance_after_minor = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "postings"
        constraints = [models.CheckConstraint(condition=~Q(amount_minor=0), name="postings_amount_nonzero")]
        indexes = [models.Index(fields=["account", "-id"], name="postings_account_id_desc")]


class TransferStatus(models.TextChoices):
    COMPLETED = "completed"
    FLAGGED = "flagged"
    REJECTED = "rejected"


class Transfer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entry = models.OneToOneField(JournalEntry, on_delete=models.PROTECT, related_name="transfer")
    from_account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    to_account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    amount_minor = models.BigIntegerField()
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=10, choices=TransferStatus.choices, default=TransferStatus.COMPLETED)
    comment = models.CharField(max_length=140, blank=True, default="")
    created_by = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "transfers"
        constraints = [
            models.CheckConstraint(condition=Q(amount_minor__gt=0), name="transfers_amount_positive"),
            models.CheckConstraint(condition=~Q(from_account=F("to_account")), name="transfers_distinct_accounts"),
        ]


class CardStatus(models.TextChoices):
    ACTIVE = "active"
    FROZEN = "frozen"
    CLOSED = "closed"


class Card(models.Model):
    """Карта. Полный номер (PAN) и CVV НЕ хранятся: показываются один раз при выпуске.
    Для поиска «перевод на карту» хранится HMAC номера (pan_hash), по нему номер не восстановить."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="cards")
    owner_id = models.UUIDField(db_index=True)
    brand = models.CharField(max_length=12)  # visa | mastercard
    bin = models.CharField(max_length=6)
    last4 = models.CharField(max_length=4)
    pan_hash = models.CharField(max_length=64, unique=True)
    expiry_month = models.PositiveSmallIntegerField()
    expiry_year = models.PositiveSmallIntegerField()
    holder_name = models.CharField(max_length=60)
    status = models.CharField(max_length=8, choices=CardStatus.choices, default=CardStatus.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "cards"


class IdempotencyRecord(models.Model):
    """Результат денежной операции по ключу Idempotency-Key (хранится вместе с эффектом в одной транзакции)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user_id = models.UUIDField()
    key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    response_status = models.PositiveSmallIntegerField(null=True)
    response_body = models.JSONField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "idempotency_records"
        constraints = [models.UniqueConstraint(fields=["user_id", "key"], name="idem_user_key_uniq")]


class FraudCaseStatus(models.TextChoices):
    PENDING = "pending"
    RELEASED = "released"
    REJECTED = "rejected"


class FraudCase(models.Model):
    """Задержанный антифродом перевод. Деньги не списаны, а зарезервированы (hold_minor на счёте).
    Таблица изменяемая (в отличие от transfers): оператор меняет статус. Перевод создаётся только при release."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    from_account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    to_account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    amount_minor = models.BigIntegerField()
    currency = models.CharField(max_length=3)
    comment = models.CharField(max_length=140, blank=True, default="")
    to_description = models.CharField(max_length=255, blank=True, default="")
    created_by = models.UUIDField()
    score = models.IntegerField()
    reasons = models.JSONField(default=list)
    rules_version = models.CharField(max_length=10)
    status = models.CharField(max_length=10, choices=FraudCaseStatus.choices, default=FraudCaseStatus.PENDING)
    decided_by = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=255, blank=True, default="")
    transfer = models.OneToOneField(Transfer, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "fraud_cases"
        indexes = [models.Index(fields=["status", "created_at"])]
        constraints = [
            models.CheckConstraint(condition=Q(amount_minor__gt=0), name="fraud_cases_amount_positive"),
            models.CheckConstraint(condition=Q(status__in=["pending", "released", "rejected"]), name="fraud_cases_status_valid"),
        ]
