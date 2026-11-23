"""Защита ledger на уровне Postgres. Приложение может ошибиться, база не даст записать плохое.

1. Составной FK: проводка и её счёт обязаны быть в одной валюте.
2. BEFORE INSERT на postings: баланс счёта меняется ТОЛЬКО здесь (SECURITY DEFINER), проставляется balance_after.
   Если баланс уходит ниже hold, срабатывает CHECK accounts_available_nonneg (овердрафт невозможен).
3. DEFERRED constraint trigger: при COMMIT сумма проводок записи по каждой валюте равна 0, у записи есть проводки.
4. Проводки и записи неизменяемы: UPDATE, DELETE, TRUNCATE запрещены триггером (даже owner-у).
5. Права app-роли: нельзя UPDATE/DELETE проводок, записей, переводов; в accounts можно менять только status и hold_minor.
"""
import os

from django.db import migrations

FORWARD = r"""
ALTER TABLE postings
  ADD CONSTRAINT postings_account_currency_fk
  FOREIGN KEY (account_id, currency) REFERENCES accounts (id, currency);

CREATE FUNCTION ledger_apply_posting() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
  acc_status text;
  new_balance bigint;
BEGIN
  SELECT status INTO acc_status FROM accounts WHERE id = NEW.account_id AND currency = NEW.currency FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'ledger: account % not found for currency %', NEW.account_id, NEW.currency USING ERRCODE = '23503';
  END IF;
  IF acc_status <> 'active' THEN
    RAISE EXCEPTION 'ledger: account % is not active', NEW.account_id USING ERRCODE = 'ZA001';
  END IF;
  UPDATE accounts SET balance_minor = balance_minor + NEW.amount_minor
   WHERE id = NEW.account_id RETURNING balance_minor INTO new_balance;
  NEW.balance_after_minor := new_balance;
  RETURN NEW;
END $$;
CREATE TRIGGER postings_apply BEFORE INSERT ON postings FOR EACH ROW EXECUTE FUNCTION ledger_apply_posting();

CREATE FUNCTION ledger_check_balanced() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM postings WHERE entry_id = NEW.entry_id GROUP BY currency HAVING sum(amount_minor) <> 0) THEN
    RAISE EXCEPTION 'ledger: entry % is not balanced', NEW.entry_id USING ERRCODE = '23514';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER postings_balanced AFTER INSERT ON postings
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION ledger_check_balanced();

CREATE FUNCTION ledger_check_entry_has_postings() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM postings WHERE entry_id = NEW.id) THEN
    RAISE EXCEPTION 'ledger: entry % has no postings', NEW.id USING ERRCODE = '23514';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER entries_not_empty AFTER INSERT ON journal_entries
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION ledger_check_entry_has_postings();

CREATE FUNCTION ledger_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'ledger is append-only: % on % is not allowed', TG_OP, TG_TABLE_NAME USING ERRCODE = '42501';
END $$;
CREATE TRIGGER postings_immutable BEFORE UPDATE OR DELETE ON postings FOR EACH ROW EXECUTE FUNCTION ledger_immutable();
CREATE TRIGGER entries_immutable BEFORE UPDATE OR DELETE ON journal_entries FOR EACH ROW EXECUTE FUNCTION ledger_immutable();
CREATE TRIGGER postings_no_truncate BEFORE TRUNCATE ON postings FOR EACH STATEMENT EXECUTE FUNCTION ledger_immutable();
CREATE TRIGGER entries_no_truncate BEFORE TRUNCATE ON journal_entries FOR EACH STATEMENT EXECUTE FUNCTION ledger_immutable();
"""

BACKWARD = r"""
DROP TRIGGER IF EXISTS entries_no_truncate ON journal_entries;
DROP TRIGGER IF EXISTS postings_no_truncate ON postings;
DROP TRIGGER IF EXISTS entries_immutable ON journal_entries;
DROP TRIGGER IF EXISTS postings_immutable ON postings;
DROP TRIGGER IF EXISTS entries_not_empty ON journal_entries;
DROP TRIGGER IF EXISTS postings_balanced ON postings;
DROP TRIGGER IF EXISTS postings_apply ON postings;
DROP FUNCTION IF EXISTS ledger_immutable();
DROP FUNCTION IF EXISTS ledger_check_entry_has_postings();
DROP FUNCTION IF EXISTS ledger_check_balanced();
DROP FUNCTION IF EXISTS ledger_apply_posting();
ALTER TABLE postings DROP CONSTRAINT IF EXISTS postings_account_currency_fk;
"""


def grants(apps, schema_editor):
    role = os.environ.get("BANK_DB_USER", "bank_app")
    cursor = schema_editor.connection.cursor()
    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
    if cursor.fetchone() is None:
        return  # роли нет (например, тестовая база): права не настраиваем
    q = schema_editor.quote_name(role)
    for stmt in (
        f"REVOKE UPDATE, DELETE, TRUNCATE ON journal_entries, postings, transfers FROM {q}",
        f"REVOKE UPDATE, DELETE, TRUNCATE ON accounts FROM {q}",
        f"GRANT UPDATE (status, hold_minor) ON accounts TO {q}",
        f"GRANT SELECT, INSERT ON journal_entries, postings, transfers, accounts TO {q}",
    ):
        cursor.execute(stmt)


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [
        migrations.RunSQL(FORWARD, BACKWARD),
        migrations.RunPython(grants, migrations.RunPython.noop),
    ]
