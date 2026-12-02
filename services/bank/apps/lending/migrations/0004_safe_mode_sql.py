"""Правила безопасного режима на уровне Postgres:
FK получателя на счёт, не больше 20 доверенных на клиента (триггер с advisory-локом),
нельзя добавить свой собственный счёт, клиент в записи не меняется,
права роли приложения: trusted_recipients можно удалять, safe_mode_settings без DELETE.
"""
import os

from django.db import migrations

FORWARD = """
ALTER TABLE trusted_recipients ADD CONSTRAINT trusted_recipients_account_fk
    FOREIGN KEY (recipient_account_id) REFERENCES accounts (id) ON DELETE RESTRICT;

CREATE FUNCTION trusted_recipients_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    acc_owner uuid;
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT owner_id INTO acc_owner FROM accounts WHERE id = NEW.recipient_account_id;
        IF acc_owner IS NOT NULL AND acc_owner = NEW.client_id THEN
            RAISE EXCEPTION 'trusted_self: нельзя добавить свой счёт' USING ERRCODE = 'ZS002';
        END IF;
        PERFORM pg_advisory_xact_lock(hashtext('trusted:' || NEW.client_id::text));
        IF (SELECT count(*) FROM trusted_recipients WHERE client_id = NEW.client_id) >= 20 THEN
            RAISE EXCEPTION 'trusted_limit: не больше 20 доверенных получателей' USING ERRCODE = 'ZS001';
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trusted_recipients_guard_ins BEFORE INSERT ON trusted_recipients
    FOR EACH ROW EXECUTE FUNCTION trusted_recipients_guard();

CREATE FUNCTION safe_mode_client_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.client_id IS DISTINCT FROM OLD.client_id THEN
        RAISE EXCEPTION 'client_immutable: клиент в записи не меняется' USING ERRCODE = 'ZS003';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER safe_mode_settings_client_immutable BEFORE UPDATE ON safe_mode_settings
    FOR EACH ROW EXECUTE FUNCTION safe_mode_client_immutable();
CREATE TRIGGER trusted_recipients_client_immutable BEFORE UPDATE ON trusted_recipients
    FOR EACH ROW EXECUTE FUNCTION safe_mode_client_immutable();
"""

BACKWARD = """
DROP TRIGGER IF EXISTS trusted_recipients_client_immutable ON trusted_recipients;
DROP TRIGGER IF EXISTS safe_mode_settings_client_immutable ON safe_mode_settings;
DROP FUNCTION IF EXISTS safe_mode_client_immutable();
DROP TRIGGER IF EXISTS trusted_recipients_guard_ins ON trusted_recipients;
DROP FUNCTION IF EXISTS trusted_recipients_guard();
ALTER TABLE trusted_recipients DROP CONSTRAINT IF EXISTS trusted_recipients_account_fk;
"""


def grants(apps, schema_editor):
    role = os.environ.get("BANK_DB_USER", "bank_app")
    cursor = schema_editor.connection.cursor()
    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
    if cursor.fetchone() is None:
        return
    q = schema_editor.quote_name(role)
    for stmt in (
        f"REVOKE ALL ON safe_mode_settings FROM {q}",
        f"REVOKE ALL ON trusted_recipients FROM {q}",
        # настройки: создать и менять лимит/дату, без DELETE и без смены клиента
        f"GRANT SELECT, INSERT ON safe_mode_settings TO {q}",
        f"GRANT UPDATE (daily_limit_minor, updated_at) ON safe_mode_settings TO {q}",
        # доверенные: добавлять, читать, удалять; менять нельзя
        f"GRANT SELECT, INSERT, DELETE ON trusted_recipients TO {q}",
    ):
        cursor.execute(stmt)


class Migration(migrations.Migration):
    dependencies = [("lending", "0003_safe_mode"), ("lending", "0002_deposits_sql")]
    operations = [
        migrations.RunSQL(FORWARD, BACKWARD),
        migrations.RunPython(grants, migrations.RunPython.noop),
    ]