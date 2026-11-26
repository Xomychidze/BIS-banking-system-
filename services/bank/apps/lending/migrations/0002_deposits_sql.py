"""Правила депозитов на уровне БД (то, что нельзя обойти кодом приложения):
FK на счёт клиента, не больше 5 активных вкладов на клиента (триггер с advisory-локом),
закрытый вклад не открыть заново, роль приложения не удаляет вклады и меняет только статус/закрытие,
формула процентов как SQL-функция и представление «сверка» (баланс счёта Депозиты = сумма активных вкладов).
"""
import os

from django.db import migrations

FORWARD = """
ALTER TABLE deposits ADD CONSTRAINT deposits_account_fk FOREIGN KEY (account_id, currency)
    REFERENCES accounts (id, currency) ON DELETE RESTRICT;

CREATE FUNCTION deposits_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'active' THEN
            RAISE EXCEPTION 'deposits_new_must_be_active' USING ERRCODE = 'ZD002';
        END IF;
        PERFORM pg_advisory_xact_lock(hashtext('deposits:' || NEW.owner_id::text));
        IF (SELECT count(*) FROM deposits WHERE owner_id = NEW.owner_id AND status = 'active') >= 5 THEN
            RAISE EXCEPTION 'deposits_limit: не больше 5 активных вкладов' USING ERRCODE = 'ZD001';
        END IF;
    ELSIF TG_OP = 'UPDATE' THEN
        IF OLD.status = 'closed' THEN
            RAISE EXCEPTION 'deposits_closed_immutable' USING ERRCODE = 'ZD003';
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER deposits_guard_ins BEFORE INSERT ON deposits FOR EACH ROW EXECUTE FUNCTION deposits_guard();
CREATE TRIGGER deposits_guard_upd BEFORE UPDATE ON deposits FOR EACH ROW EXECUTE FUNCTION deposits_guard();

-- Та же формула, что lending/accruals.py: (2*P*rate_bps*days + 10000*365) / (2*10000*365), целочисленно
CREATE FUNCTION deposit_accrued_minor(p bigint, rate_bps integer, days integer) RETURNS bigint
LANGUAGE sql IMMUTABLE AS $$
    SELECT ((2 * p * rate_bps * days + 10000 * 365) / (2 * 10000 * 365))::bigint
$$;

-- Сверка: должно быть diff_minor = 0 по каждой валюте
CREATE VIEW deposits_reconciliation AS
SELECT a.currency,
       a.balance_minor AS ledger_minor,
       COALESCE(s.total, 0)::bigint AS active_principal_minor,
       (a.balance_minor - COALESCE(s.total, 0))::bigint AS diff_minor
FROM accounts a
LEFT JOIN (SELECT currency, sum(amount_minor) AS total FROM deposits WHERE status = 'active' GROUP BY currency) s
       ON s.currency = a.currency
WHERE a.owner_id = '00000000-0000-0000-0000-000000000001' AND a.kind = 'system';
"""

BACKWARD = """
DROP VIEW IF EXISTS deposits_reconciliation;
DROP FUNCTION IF EXISTS deposit_accrued_minor(bigint, integer, integer);
DROP TRIGGER IF EXISTS deposits_guard_upd ON deposits;
DROP TRIGGER IF EXISTS deposits_guard_ins ON deposits;
DROP FUNCTION IF EXISTS deposits_guard();
ALTER TABLE deposits DROP CONSTRAINT IF EXISTS deposits_account_fk;
"""


def grants(apps, schema_editor):
    role = os.environ.get("BANK_DB_USER", "bank_app")
    cursor = schema_editor.connection.cursor()
    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
    if cursor.fetchone() is None:
        return
    q = schema_editor.quote_name(role)
    for stmt in (
        f"REVOKE UPDATE, DELETE, TRUNCATE ON deposits FROM {q}",
        f"GRANT SELECT, INSERT ON deposits TO {q}",
        f"GRANT UPDATE (status, closed_at, payout_minor) ON deposits TO {q}",
        f"GRANT SELECT ON deposits_reconciliation TO {q}",
    ):
        cursor.execute(stmt)


class Migration(migrations.Migration):
    dependencies = [("lending", "0001_deposits"), ("core", "0003_fraud_cases")]
    operations = [
        migrations.RunSQL(FORWARD, BACKWARD),
        migrations.RunPython(grants, migrations.RunPython.noop),
    ]
