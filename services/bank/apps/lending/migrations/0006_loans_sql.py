"""Правила кредитов на уровне Postgres: FK на счёт, не больше 3 активных кредитов на клиента,
сумма платежей не больше кредита плюс проценты, оплаченный платёж не меняется,
права роли приложения: без DELETE, менять только status (loans) и status, paid_at (loan_payments).
"""
import os

from django.db import migrations

FORWARD = """
ALTER TABLE loans ADD CONSTRAINT loans_account_fk FOREIGN KEY (account_id, currency)
    REFERENCES accounts (id, currency) ON DELETE RESTRICT;

CREATE FUNCTION loans_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status <> 'active' THEN
        RAISE EXCEPTION 'loans_new_must_be_active' USING ERRCODE = 'ZL002';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtext('loans:' || NEW.client_id::text));
    IF (SELECT count(*) FROM loans WHERE client_id = NEW.client_id AND status = 'active') >= 3 THEN
        RAISE EXCEPTION 'loans_limit: не больше 3 активных кредитов' USING ERRCODE = 'ZL001';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER loans_guard_ins BEFORE INSERT ON loans FOR EACH ROW EXECUTE FUNCTION loans_guard();

-- Платежи: основной долг в сумме не больше кредита, проценты не больше amount*rate*term/12 (с округлением вверх + 1 тиын на платёж)
CREATE FUNCTION loan_payments_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    l_amount bigint; l_rate integer; l_term integer;
    sum_p numeric; sum_i numeric; max_i numeric;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.status = 'paid' THEN
            RAISE EXCEPTION 'loan_payment_paid_immutable' USING ERRCODE = 'ZL003';
        END IF;
        RETURN NEW;
    END IF;
    PERFORM pg_advisory_xact_lock(hashtext('loan_payments:' || NEW.loan_id::text));
    SELECT amount_minor, rate_bps, term_months INTO l_amount, l_rate, l_term FROM loans WHERE id = NEW.loan_id;
    IF NOT FOUND THEN
        RETURN NEW;  -- FK сам даст ошибку
    END IF;
    SELECT COALESCE(sum(principal_minor), 0) + NEW.principal_minor,
           COALESCE(sum(interest_minor), 0) + NEW.interest_minor
      INTO sum_p, sum_i FROM loan_payments WHERE loan_id = NEW.loan_id;
    max_i := ceil(l_amount::numeric * l_rate * l_term / 120000) + l_term;
    IF sum_p > l_amount OR sum_i > max_i THEN
        RAISE EXCEPTION 'loan_payments_total_exceeds_loan' USING ERRCODE = 'ZL004';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER loan_payments_guard_ins BEFORE INSERT ON loan_payments FOR EACH ROW EXECUTE FUNCTION loan_payments_guard();
CREATE TRIGGER loan_payments_guard_upd BEFORE UPDATE ON loan_payments FOR EACH ROW EXECUTE FUNCTION loan_payments_guard();
"""

BACKWARD = """
DROP TRIGGER IF EXISTS loan_payments_guard_upd ON loan_payments;
DROP TRIGGER IF EXISTS loan_payments_guard_ins ON loan_payments;
DROP FUNCTION IF EXISTS loan_payments_guard();
DROP TRIGGER IF EXISTS loans_guard_ins ON loans;
DROP FUNCTION IF EXISTS loans_guard();
ALTER TABLE loans DROP CONSTRAINT IF EXISTS loans_account_fk;
"""


def grants(apps, schema_editor):
    role = os.environ.get("BANK_DB_USER", "bank_app")
    cursor = schema_editor.connection.cursor()
    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
    if cursor.fetchone() is None:
        return
    q = schema_editor.quote_name(role)
    for stmt in (
        f"REVOKE ALL ON loans FROM {q}",
        f"REVOKE ALL ON loan_payments FROM {q}",
        f"GRANT SELECT, INSERT ON loans TO {q}",
        f"GRANT UPDATE (status) ON loans TO {q}",
        f"GRANT SELECT, INSERT ON loan_payments TO {q}",
        f"GRANT UPDATE (status, paid_at) ON loan_payments TO {q}",
    ):
        cursor.execute(stmt)


class Migration(migrations.Migration):
    dependencies = [("lending", "0005_loans"), ("lending", "0004_safe_mode_sql")]
    operations = [
        migrations.RunSQL(FORWARD, BACKWARD),
        migrations.RunPython(grants, migrations.RunPython.noop),
    ]