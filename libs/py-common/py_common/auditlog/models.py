import uuid

from django.db import models


class AuditLog(models.Model):
    """Журнал действий. Append-only: UPDATE и DELETE запрещены триггером в Postgres."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.CharField(max_length=128)  # user id или "system"
    action = models.CharField(max_length=64)  # напр. "transfer.create"
    object_type = models.CharField(max_length=64)
    object_id = models.CharField(max_length=128, blank=True, default="")
    details = models.JSONField(default=dict)
    correlation_id = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        db_table = "audit_log"
        indexes = [
            models.Index(fields=["actor", "-created_at"]),
            models.Index(fields=["object_type", "object_id"]),
        ]
