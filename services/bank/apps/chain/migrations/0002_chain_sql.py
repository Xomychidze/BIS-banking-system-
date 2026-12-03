"""Правила цепочки на уровне Postgres: блоки только добавляются, каждый ссылается на хэш предыдущего,
диапазон проводок растёт. Роль приложения: SELECT и INSERT (UPDATE/DELETE/TRUNCATE нет и триггером тоже)."""
import os

from django.db import migrations

FORWARD = """
CREATE FUNCTION chain_blocks_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    prev chain_blocks%ROWTYPE;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'chain_immutable: цепочка только дописывается' USING ERRCODE = 'ZC001';
    END IF;
    SELECT * INTO prev FROM chain_blocks ORDER BY height DESC LIMIT 1;
    IF NOT FOUND THEN
        IF NEW.height <> 1 OR NEW.prev_hash <> repeat('0', 64) THEN
            RAISE EXCEPTION 'chain_genesis: первый блок ссылается на нулевой хэш' USING ERRCODE = 'ZC002';
        END IF;
    ELSIF NEW.height <> prev.height + 1 OR NEW.prev_hash <> prev.block_hash OR NEW.first_posting_id <= prev.last_posting_id THEN
        RAISE EXCEPTION 'chain_link: блок не продолжает цепочку' USING ERRCODE = 'ZC003';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER chain_blocks_guard_ins BEFORE INSERT ON chain_blocks FOR EACH ROW EXECUTE FUNCTION chain_blocks_guard();
CREATE TRIGGER chain_blocks_immutable BEFORE UPDATE OR DELETE ON chain_blocks FOR EACH ROW EXECUTE FUNCTION chain_blocks_guard();
CREATE TRIGGER chain_blocks_no_truncate BEFORE TRUNCATE ON chain_blocks FOR EACH STATEMENT EXECUTE FUNCTION chain_blocks_guard();
"""

BACKWARD = """
DROP TRIGGER IF EXISTS chain_blocks_no_truncate ON chain_blocks;
DROP TRIGGER IF EXISTS chain_blocks_immutable ON chain_blocks;
DROP TRIGGER IF EXISTS chain_blocks_guard_ins ON chain_blocks;
DROP FUNCTION IF EXISTS chain_blocks_guard();
"""


def grants(apps, schema_editor):
    role = os.environ.get("BANK_DB_USER", "bank_app")
    cursor = schema_editor.connection.cursor()
    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
    if cursor.fetchone() is None:
        return
    q = schema_editor.quote_name(role)
    cursor.execute(f"REVOKE ALL ON chain_blocks FROM {q}")
    cursor.execute(f"GRANT SELECT, INSERT ON chain_blocks TO {q}")


class Migration(migrations.Migration):
    dependencies = [("chain", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD), migrations.RunPython(grants, migrations.RunPython.noop)]
