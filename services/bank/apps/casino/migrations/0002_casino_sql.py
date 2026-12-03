"""Правила казино на уровне Postgres: ставки неизменяемы, у сидов роль приложения меняет только
nonce/active/revealed_at (server_seed и его хэш не переписать). Сверка: счёт казино = минус сумма результатов клиентов."""
import importlib
import os

from django.db import migrations

_lend = importlib.import_module("apps.lending.migrations.0008_integrity_system_accounts")
_CHECK = """
    UNION ALL
    SELECT 'casino_account_equals_bets'::text,
           COALESCE(bool_and(a.balance_minor = COALESCE(c.total, 0)), true),
           COALESCE(sum(abs(a.balance_minor - COALESCE(c.total, 0))), 0)::bigint
    FROM accounts a
    LEFT JOIN (SELECT -sum(net_minor) AS total FROM casino_bets) c ON true
    WHERE a.owner_id = '00000000-0000-0000-0000-000000000004' AND a.kind = 'system' AND a.currency = 'KZT'
$$;"""
_head, _sep, _tail = _lend.FORWARD.rpartition("\n$$;")
REPORT = _head + _CHECK + _tail
assert _sep and "casino_account_equals_bets" in REPORT

FORWARD = """
CREATE FUNCTION casino_bets_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'casino_bets_immutable: ставки не изменяются' USING ERRCODE = 'ZK001';
END $$;
CREATE TRIGGER casino_bets_no_change BEFORE UPDATE OR DELETE ON casino_bets FOR EACH ROW EXECUTE FUNCTION casino_bets_immutable();
CREATE TRIGGER casino_bets_no_truncate BEFORE TRUNCATE ON casino_bets FOR EACH STATEMENT EXECUTE FUNCTION casino_bets_immutable();

CREATE FUNCTION casino_seeds_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'casino_seeds_nodelete: сиды не удаляются' USING ERRCODE = 'ZK002';
    END IF;
    IF NEW.server_seed <> OLD.server_seed OR NEW.server_seed_hash <> OLD.server_seed_hash OR NEW.client_seed <> OLD.client_seed THEN
        RAISE EXCEPTION 'casino_seed_fixed: сид нельзя изменить' USING ERRCODE = 'ZK003';
    END IF;
    IF NEW.nonce < OLD.nonce THEN
        RAISE EXCEPTION 'casino_nonce_back: nonce только растёт' USING ERRCODE = 'ZK004';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER casino_seeds_guard_upd BEFORE UPDATE OR DELETE ON casino_seeds FOR EACH ROW EXECUTE FUNCTION casino_seeds_guard();
""" + REPORT

BACKWARD = """
DROP TRIGGER IF EXISTS casino_seeds_guard_upd ON casino_seeds;
DROP FUNCTION IF EXISTS casino_seeds_guard();
DROP TRIGGER IF EXISTS casino_bets_no_truncate ON casino_bets;
DROP TRIGGER IF EXISTS casino_bets_no_change ON casino_bets;
DROP FUNCTION IF EXISTS casino_bets_immutable();
""" + _lend.FORWARD.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION")


def grants(apps, schema_editor):
    role = os.environ.get("BANK_DB_USER", "bank_app")
    cursor = schema_editor.connection.cursor()
    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
    if cursor.fetchone() is None:
        return
    q = schema_editor.quote_name(role)
    for stmt in (
        f"REVOKE ALL ON casino_bets FROM {q}", f"REVOKE ALL ON casino_seeds FROM {q}",
        f"GRANT SELECT, INSERT ON casino_bets TO {q}",
        f"GRANT SELECT, INSERT ON casino_seeds TO {q}",
        f"GRANT UPDATE (nonce, active, revealed_at) ON casino_seeds TO {q}",
    ):
        cursor.execute(stmt)


class Migration(migrations.Migration):
    dependencies = [("casino", "0001_initial"), ("lending", "0009_safe_mode_enabled")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD), migrations.RunPython(grants, migrations.RunPython.noop)]
