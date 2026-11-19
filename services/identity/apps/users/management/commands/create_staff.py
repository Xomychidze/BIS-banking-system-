"""Создать оператора или админа (через регистрацию их не создать).

    python manage.py create_staff --email op@bank.kz --role operator
    (пароль спросит; для скриптов: переменная STAFF_PASSWORD)
"""
import getpass
import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from py_common.audit import write_audit

from apps.users.models import Role, User


class Command(BaseCommand):
    help = "Создаёт сотрудника банка (operator или admin) или меняет роль/пароль существующего"

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--role", choices=[Role.OPERATOR, Role.ADMIN], required=True)
        parser.add_argument("--full-name", default="")

    def handle(self, *args, email, role, full_name, **opts):
        email = email.strip().lower()
        password = os.environ.get("STAFF_PASSWORD") or getpass.getpass("Пароль (минимум 10 символов): ")
        if len(password) < 10:
            raise CommandError("Пароль короче 10 символов")
        with transaction.atomic():
            user = User.objects.filter(email=email).first()
            if user is None:
                user = User.objects.create_user(email, password, full_name=full_name, role=role)
                action = "staff.create"
            else:
                user.role = role
                user.set_password(password)
                user.save(update_fields=["role", "password"])
                action = "staff.update"
            write_audit("system", action, ("user", str(user.id)), {"role": role})
        self.stdout.write(self.style.SUCCESS(f"{email}: {role} (id {user.id})"))
