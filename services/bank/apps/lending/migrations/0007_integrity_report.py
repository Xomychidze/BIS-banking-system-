"""Сверка всего банка: bank_integrity_report() возвращает (check_name, ok, diff_minor).
Служебные счета: Депозиты owner=uuid(1), Кредиты owner=uuid(2), Копилки owner=uuid(3), kind='system'."""
import os

from django.db import migrations

FORWARD = """
CREATE FUNCTION bank_integrity_report() RETURNS TABLE (check_name text, ok boolean, diff_minor bigint)
LANGUAGE sql STABLE AS $$
    SELECT 'ledger_zero_sum_per_currency'::text,
           COALESCE(bool_and(t.s = 0), true),
           COALESCE(sum(abs(t.s)), 0)::bigint
    FROM (SELECT a.currency, sum(p.amount_minor) AS s
          FROM postings p JOIN accounts a ON a.id = p.account_id GROUP BY a.currency) t
    UNION ALL
    SELECT 'account_balance_equals_postings'::text,
           count(*) = 0,
           COALESCE(sum(abs(t.d)), 0)::bigint
    FROM (SELECT a.balance_minor - COALESCE(sum(p.amount_minor), 0) AS d
          FROM accounts a LEFT JOIN postings p ON p.account_id = a.id
          GROUP BY a.id, a.balance_minor
          HAVING a.balance_minor <> COALESCE(sum(p.amount_minor), 0)) t
    UNION ALL
    SELECT 'hold_not_above_balance'::text,
           count(*) = 0,
           COALESCE(sum(a.hold_minor - a.balance_minor), 0)::bigint
    FROM accounts a WHERE a.hold_minor > a.balance_minor
    UNION ALL
    SELECT 'deposits_account_equals_active_deposits'::text,
           COALESCE(bool_and(d.diff_minor = 0), true),
           COALESCE(sum(abs(d.diff_minor)), 0)::bigint
    FROM deposits_reconciliation d
    UNION ALL
    SELECT 'loans_account_equals_outstanding_principal'::text,
           COALESCE(bool_and(a.balance_minor = COALESCE(s.total, 0)), true),
           COALESCE(sum(abs(a.balance_minor - COALESCE(s.total, 0))), 0)::bigint
    FROM accounts a
    LEFT JOIN (SELECT l.currency, sum(lp.principal_minor) AS total
               FROM loan_payments lp JOIN loans l ON l.id = lp.loan_id
               WHERE lp.status <> 'paid' GROUP BY l.currency) s ON s.currency = a.currency
    WHERE a.owner_id = '00000000-0000-0000-0000-000000000002' AND a.kind = 'system'
    UNION ALL
    SELECT 'savings_account_equals_active_goals'::text,
           COALESCE(bool_and(a.balance_minor = COALESCE(g.total, 0)), true),
           COALESCE(sum(abs(a.balance_minor - COALESCE(g.total, 0))), 0)::bigint
    FROM accounts a
    LEFT JOIN (SELECT sum(saved_minor) AS total FROM goals WHERE status = 'active') g ON true
    WHERE a.owner_id = '00000000-0000-0000-0000-000000000003' AND a.kind = 'system' AND a.currency = 'KZT'
$$;
"""

BACKWARD = "DROP FUNCTION IF EXISTS bank_integrity_report();"


def grants(apps, schema_editor):
    role = os.environ.get("BANK_DB_USER", "bank_app")
    cursor = schema_editor.connection.cursor()
    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
    if cursor.fetchone() is None:
        return
    cursor.execute(f"GRANT EXECUTE ON FUNCTION bank_integrity_report() TO {schema_editor.quote_name(role)}")


class Migration(migrations.Migration):
    dependencies = [("lending", "0006_loans_sql"), ("savings", "0002_goals_sql")]
    operations = [
        migrations.RunSQL(FORWARD, BACKWARD),
        migrations.RunPython(grants, migrations.RunPython.noop),
    ]