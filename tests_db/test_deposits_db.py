"""Правила депозитов на уровне Postgres: CHECK, лимит 5 активных, права роли приложения, формула процентов, сверка."""
import uuid

import psycopg
import pytest
from support import add_deposit

OWNER_ID_DEPOSITS = uuid.UUID(int=1)


def _fails(conn, exc_type, **kw):
    with pytest.raises(exc_type):
        add_deposit(conn, **kw)
    conn.rollback()


@pytest.mark.parametrize("kw", [
    {"amount": 0}, {"amount": -5},
    {"rate": -1}, {"rate": 10001},
    {"term": 0}, {"term": -30},
])
def test_check_constraints_reject_bad_values(bank, app, kw):
    acc = bank.account()
    _fails(app, psycopg.errors.CheckViolation, account_id=acc, **kw)


def test_boundary_values_are_allowed(bank, app):
    acc = bank.account()
    add_deposit(app, acc, rate=0)
    add_deposit(app, acc, rate=10000, term=1, amount=1)


def test_unknown_status_is_rejected(bank, app):
    acc = bank.account()
    dep = add_deposit(app, acc)
    with pytest.raises(psycopg.errors.CheckViolation):
        app.execute("update deposits set status = 'weird' where id = %s", (dep,))
    app.rollback()
    with pytest.raises(psycopg.Error):  # и при вставке неизвестный статус не пройдёт
        add_deposit(app, acc, status="weird")
    app.rollback()


def test_new_deposit_cannot_be_closed_on_insert(bank, app):
    acc = bank.account()
    with pytest.raises(psycopg.errors.Error) as exc:
        add_deposit(app, acc, status="closed", closed_at="2026-01-01", payout=1)
    assert exc.value.sqlstate == "ZD002"
    app.rollback()


def test_closed_requires_closed_at_and_payout(bank, app):
    acc = bank.account()
    dep = add_deposit(app, acc)
    with pytest.raises(psycopg.errors.CheckViolation):
        app.execute("update deposits set status = 'closed' where id = %s", (dep,))
    app.rollback()


def test_foreign_key_to_account(bank, app):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        add_deposit(app, uuid.uuid4())
    app.rollback()


def test_currency_must_match_account(bank, app):
    acc = bank.account("KZT")
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        add_deposit(app, acc, currency="USD")
    app.rollback()


def test_at_most_five_active_deposits_per_owner(bank, app):
    acc, owner = bank.account(), uuid.uuid4()
    ids = [add_deposit(app, acc, owner_id=owner) for _ in range(5)]
    with pytest.raises(psycopg.errors.Error) as exc:
        add_deposit(app, acc, owner_id=owner)
    assert exc.value.sqlstate == "ZD001"
    app.rollback()
    # чужой клиент не затронут
    add_deposit(app, acc, owner_id=uuid.uuid4())
    # закрыли один: можно открыть новый
    app.execute("update deposits set status='closed', closed_at=now(), payout_minor=1000 where id=%s", (ids[0],))
    app.commit()
    add_deposit(app, acc, owner_id=owner)


def test_app_role_cannot_delete_deposits(bank, app):
    dep = add_deposit(app, bank.account())
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute("delete from deposits where id = %s", (dep,))
    app.rollback()


@pytest.mark.parametrize("column,value", [("amount_minor", 1), ("rate_bps", 9999), ("term_days", 5), ("owner_id", uuid.uuid4())])
def test_app_role_cannot_change_terms(bank, app, column, value):
    dep = add_deposit(app, bank.account())
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute(f"update deposits set {column} = %s where id = %s", (value, dep))
    app.rollback()


def test_app_role_can_close_but_closed_is_immutable(bank, app):
    dep = add_deposit(app, bank.account())
    app.execute("update deposits set status='closed', closed_at=now(), payout_minor=1500 where id=%s", (dep,))
    app.commit()
    with pytest.raises(psycopg.errors.Error) as exc:
        app.execute("update deposits set payout_minor = 999999 where id = %s", (dep,))
    assert exc.value.sqlstate == "ZD003"
    app.rollback()


def test_app_role_cannot_truncate(bank, app):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute("truncate deposits")
    app.rollback()


# ---- формула процентов в SQL = формуле в Python
def _py(p, bps, days):
    return (2 * p * bps * days + 10000 * 365) // (2 * 10000 * 365)


def test_interest_100000_at_12_percent_for_30_days(app):
    # 100 000 ₸ = 10 000 000 тиын; 12% годовых; 30 дней: 10 000 000 * 0,12 * 30 / 365 = 98 630,13 -> 98 630 тиын
    got = app.execute("select deposit_accrued_minor(10000000, 1200, 30)").fetchone()[0]
    assert got == 98_630 == _py(10_000_000, 1200, 30)


@pytest.mark.parametrize("p,bps,days", [(1_000_000, 1200, 1), (1_000_000, 1200, 365), (1, 10000, 365), (0, 800, 30),
                                        (123_456_789, 1000, 180), (10_000_000_00, 1200, 365), (999_99, 0, 30)])
def test_sql_interest_matches_python(app, p, bps, days):
    assert app.execute("select deposit_accrued_minor(%s, %s, %s)", (p, bps, days)).fetchone()[0] == _py(p, bps, days)


# ---- сверка: баланс счёта «Депозиты» = сумма активных вкладов
def _deposits_account(conn):
    row = conn.execute("select id from accounts where owner_id = %s and kind='system' and currency='KZT'",
                       (OWNER_ID_DEPOSITS,)).fetchone()
    if row:
        return row[0]
    acc = uuid.uuid4()
    conn.execute("insert into accounts (id, owner_id, currency, kind, status, number, balance_minor, hold_minor, created_at)"
                 " values (%s,%s,'KZT','system','active','DEPOSITS-KZT',0,0,now())", (acc, OWNER_ID_DEPOSITS))
    conn.commit()
    return acc


def _diff(conn):
    conn.commit()
    return conn.execute("select diff_minor from deposits_reconciliation where currency='KZT'").fetchone()[0]


def test_reconciliation_zero_diff_when_ledger_matches_deposits(bank, app):
    dep_acc = _deposits_account(app)
    before = _diff(app)
    for amount in (50_000_00, 70_000_00, 12_345_67):
        cust = bank.account(balance=amount)
        bank.entry([(cust, -amount), (dep_acc, amount)])
        add_deposit(app, cust, amount=amount)
    assert _diff(app) == before


def test_reconciliation_detects_deposit_without_money(bank, app):
    dep_acc = _deposits_account(app)
    before = _diff(app)
    add_deposit(app, bank.account(), amount=777_00)  # договор есть, проводки нет
    assert _diff(app) == before - 777_00
    # вернём баланс в норму, чтобы не ломать соседние тесты
    cust = bank.account(balance=777_00)
    bank.entry([(cust, -777_00), (dep_acc, 777_00)])
    assert _diff(app) == before


def test_closing_deposit_keeps_reconciliation_when_money_returns(bank, app):
    dep_acc = _deposits_account(app)
    before = _diff(app)
    cust = bank.account(balance=5_000_00)
    bank.entry([(cust, -5_000_00), (dep_acc, 5_000_00)])
    dep = add_deposit(app, cust, amount=5_000_00)
    assert _diff(app) == before
    bank.entry([(dep_acc, -5_000_00), (cust, 5_000_00)])
    app.execute("update deposits set status='closed', closed_at=now(), payout_minor=5000_00 where id=%s", (dep,))
    app.commit()
    assert _diff(app) == before
