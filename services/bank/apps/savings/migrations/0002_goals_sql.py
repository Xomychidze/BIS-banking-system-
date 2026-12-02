"""Правила целей на уровне Postgres: не больше 10 активных (триггер с advisory-локом),
нельзя удалять, роль приложения меняет только saved_minor и status."""
import os

from django.db import migrations

FORWARD = """
CREATE FUNCTION goals_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' AND NEW.status <> 'active' THEN
        RAISE EXCEPTION 'goals_new_must_be_active' USING ERRCODE = 'ZG002';
    END IF;
    IF NEW.status = 'active' AND (TG_OP = 'INSERT' OR OLD.status <> 'active') THEN
        PERFORM pg_advisory_xact_lock(hashtext('goals:' || NEW.client_id::text));
        IF (SELECT count(*) FROM goals WHERE client_id = NEW.client_id AND status = 'active') >= 10 THEN
            RAISE EXCEPTION 'goals_limit: не больше 10 активных целей' USING ERRCODE = 'ZG001';
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER goals_guard_ins BEFORE INSERT ON goals FOR EACH ROW EXECUTE FUNCTION goals_guard();
CREATE TRIGGER goals_guard_upd BEFORE UPDATE ON goals FOR EACH ROW EXECUTE FUNCTION goals_guard();
"""

BACKWARD = """
DROP TRIGGER IF EXISTS goals_guard_upd ON goals;
DROP TRIGGER IF EXISTS goals_guard_ins ON goals;
DROP FUNCTION IF EXISTS goals_guard();
"""


def grants(apps, schema_editor):
    role = os.environ.get("BANK_DB_USER", "bank_app")
    cursor = schema_editor.connection.cursor()
    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
    if cursor.fetchone() is None:
        return
    q = schema_editor.quote_name(role)
    for stmt in (
        f"REVOKE ALL ON goals FROM {q}",
        f"GRANT SELECT, INSERT ON goals TO {q}",
        f"GRANT UPDATE (saved_minor, status) ON goals TO {q}",
    ):
        cursor.execute(stmt)


class Migration(migrations.Migration):
    dependencies = [("savings", "0001_goals")]
    operations = [
        migrations.RunSQL(FORWARD, BACKWARD),
        migrations.RunPython(grants, migrations.RunPython.noop),
    ]