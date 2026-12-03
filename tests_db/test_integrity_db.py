"""Сверка всего банка: после нормальных операций ok, подделанная строка даёт ok = false."""
import os
import pathlib

import psycopg
import pytest


def _report(conn):
    conn.commit()
    return {r[0]: (r[1], r[2]) for r in conn.execute("select check_name, ok, diff_minor from bank_integrity_report()")}


def _owner_conn():
    """Подключение суперпользователя (из .env): имитирует того, кто подделывает данные в обход приложения."""
    env = dict(os.environ)
    path = pathlib.Path(__file__).resolve().parent.parent / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                env.setdefault(key.strip(), value.strip().strip('"'))
    return psycopg.connect(
        host=env.get("DB_HOST", "localhost"), port=env.get("DB_PORT", "5432"),
        user=env.get("PG_SUPERUSER", "postgres"), password=env.get("PG_SUPERPASSWORD", "postgres"),
        dbname="bank", autocommit=True,
    )


def test_report_has_all_checks(app):
    assert set(_report(app)) == {
        "ledger_zero_sum_per_currency", "account_balance_equals_postings", "hold_not_above_balance",
        "deposits_account_equals_active_deposits", "loans_account_equals_outstanding_principal",
        "savings_account_equals_active_goals", "casino_account_equals_bets",
    }


def test_balanced_operations_keep_ledger_checks_ok(bank, app):
    before = _report(app)
    a, b = bank.account(balance=0), bank.account(balance=1000_00)
    bank.entry([(a, 100_00), (b, -100_00)])
    bank.entry([(b, 40_00), (a, -40_00)])
    after = _report(app)
    for name in ("ledger_zero_sum_per_currency", "hold_not_above_balance"):
        assert after[name][0] == before[name][0]


def test_forged_balance_is_detected(bank, app):
    acc, other = bank.account(balance=0), bank.account(balance=10_00)
    bank.entry([(acc, 10_00), (other, -10_00)])
    before = _report(app)["account_balance_equals_postings"][1]
    owner = _owner_conn()
    try:
        owner.execute("update accounts set balance_minor = balance_minor + 777 where id = %s", (acc,))
        ok, diff = _report(app)["account_balance_equals_postings"]
        assert ok is False
        assert diff == before + 777
    finally:
        owner.execute("update accounts set balance_minor = balance_minor - 777 where id = %s", (acc,))
        owner.close()
    assert _report(app)["account_balance_equals_postings"][1] == before


def test_app_role_cannot_forge_balance(bank, app):
    acc = bank.account(balance=0)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute("update accounts set balance_minor = balance_minor + 777 where id = %s", (acc,))
    app.rollback()


def test_hold_above_balance_is_blocked(bank, app):
    # hold больше баланса не пройдёт: приложение вообще не имеет права менять accounts напрямую
    acc = bank.account(balance=0)
    with pytest.raises((psycopg.errors.CheckViolation, psycopg.errors.InsufficientPrivilege)):
        app.execute("update accounts set hold_minor = 5000 where id = %s", (acc,))
    app.rollback()