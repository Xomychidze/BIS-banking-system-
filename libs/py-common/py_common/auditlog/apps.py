from django.apps import AppConfig


class AuditLogConfig(AppConfig):
    name = "py_common.auditlog"
    label = "auditlog"
    default_auto_field = "django.db.models.BigAutoField"
