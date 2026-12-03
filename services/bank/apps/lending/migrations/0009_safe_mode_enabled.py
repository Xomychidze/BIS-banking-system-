"""Безопасный режим можно выключить: строку настроек удалять нельзя (нет DELETE), поэтому флаг enabled."""
import os

from django.db import migrations, models


def grants(apps, schema_editor):
    role = os.environ.get("BANK_DB_USER", "bank_app")
    cursor = schema_editor.connection.cursor()
    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
    if cursor.fetchone() is None:
        return
    q = schema_editor.quote_name(role)
    cursor.execute(f"GRANT UPDATE (enabled) ON safe_mode_settings TO {q}")


class Migration(migrations.Migration):
    dependencies = [("lending", "0008_integrity_system_accounts")]
    operations = [
        migrations.AddField("safemodesettings", "enabled", models.BooleanField(default=True)),
        migrations.RunSQL("ALTER TABLE safe_mode_settings ALTER COLUMN enabled SET DEFAULT true", migrations.RunSQL.noop),  # прямые INSERT в тестах БД
        migrations.RunPython(grants, migrations.RunPython.noop),
    ]
