import uuid

from django.db import models
from django.db.models import Q

from apps.users.models import User


class KycApplication(models.Model):
    """Заявка клиента на проверку личности. Решение принимает оператор."""

    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="kyc_applications")
    full_name = models.CharField(max_length=200)
    iin = models.CharField(max_length=12)
    birth_date = models.DateField()
    document_number = models.CharField(max_length=20)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    reason = models.CharField(max_length=500, blank=True, default="")
    submitted_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "kyc_applications"
        ordering = ["-submitted_at"]
        constraints = [
            # у клиента не больше одной заявки на проверке
            models.UniqueConstraint(fields=["user"], condition=Q(status="pending"), name="kyc_one_pending_per_user"),
            # один ИИН не может быть у двух живых заявок/клиентов (отклонённые не считаются)
            models.UniqueConstraint(fields=["iin"], condition=Q(status__in=["pending", "approved"]), name="kyc_iin_unique_live"),
            models.CheckConstraint(condition=Q(iin__regex=r"^[0-9]{12}$"), name="kyc_iin_12_digits"),
            models.CheckConstraint(condition=~Q(status="rejected") | ~Q(reason=""), name="kyc_rejected_needs_reason"),
        ]
