"""Выставить статус KYC пользователю (пока нет очереди KYC в identity).

    python manage.py set_kyc --email client@example.com --status approved
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from py_common.audit import write_audit

from apps.users.models import KycStatus, User


class Command(BaseCommand):
    help = "Меняет kyc_status пользователя и пишет аудит"

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--status", choices=[s.value for s in KycStatus], required=True)

    def handle(self, *args, email, status, **opts):
        with transaction.atomic():
            user = User.objects.filter(email=email.strip().lower()).first()
            if user is None:
                raise CommandError("Пользователь не найден")
            user.kyc_status = status
            user.save(update_fields=["kyc_status"])
            write_audit("system", "kyc.set", ("user", str(user.id)), {"status": status})
        self.stdout.write(self.style.SUCCESS(f"{user.email}: kyc_status={status}"))
