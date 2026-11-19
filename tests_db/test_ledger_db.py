"""Инварианты ledger на уровне Postgres. Если они проходят, приложение не может записать плохие деньги,
даже если в его коде ошибка."""
import threading
import uuid

import psycopg
import pytest
from conftest import Bank, connect


def test_transfer_moves_money_and_trigger_sets_balance_after(bank, app):
    a, b = bank.account(balance=1000), bank.account()
    bank.entry([(a, -300), (b, 300)])
    assert bank.balance(a) == 700 and bank.balance(b) == 300
    rows = app.execute("select amount_minor, balance_after_minor from postings where account_id = %s order by id", (b,)).fetchall()
    assert rows == [(300, 300)]


def test_unbalanced_entry_is_rejected_at_commit(bank, app):
    a, b = bank.account(balance=1000), bank.account()
    with pytest.raises(psycopg.errors.CheckViolation, match="not balanced"):
        bank.entry([(a, -300), (b, 250)])  # 50 тиын «потерялись»
    app.rollback()
    assert bank.balance(a) == 1000 and bank.balance(b) == 0


def test_single_sided_entry_is_rejected(bank, app):
    a = bank.account(balance=1000)
    with pytest.raises(psycopg.errors.CheckViolation):
        bank.entry([(a, -100)])
    app.rollback()
    assert bank.balance(a) == 1000


def test_entry_without_postings_is_rejected(bank, app):
    with pytest.raises(psycopg.errors.CheckViolation, match="no postings"):
        app.execute("insert into journal_entries (id, kind, description, correlation_id, created_at)"
                    " values (%s, 'transfer', 'x', '', now())", (uuid.uuid4(),))
        app.commit()
    app.rollback()


def test_zero_amount_posting_is_rejected(bank, app):
    a, b = bank.account(balance=10), bank.account()
    with pytest.raises(psycopg.errors.CheckViolation):
        bank.entry([(a, 0), (b, 0)])
    app.rollback()


def test_overdraft_is_rejected_by_database(bank, app):
    a, b = bank.account(balance=100), bank.account()
    with pytest.raises(psycopg.errors.CheckViolation) as exc:
        bank.entry([(a, -101), (b, 101)])
    assert exc.value.diag.constraint_name == "accounts_available_nonneg"
    app.rollback()
    assert bank.balance(a) == 100


def test_hold_reduces_available_balance(bank, app, owner):
    a, b = bank.account(balance=100), bank.account()
    owner.execute("update accounts set hold_minor = 60 where id = %s", (a,))
    owner.commit()
    with pytest.raises(psycopg.errors.CheckViolation):
        bank.entry([(a, -50), (b, 50)])  # свободно только 40
    app.rollback()
    bank.entry([(a, -40), (b, 40)])
    assert bank.balance(a) == 60


def test_system_account_may_go_negative(bank):
    cash, a = bank.account(kind="system"), bank.account()
    bank.entry([(cash, -500), (a, 500)])
    assert bank.balance(cash) == -500


def test_currency_must_match_account(bank, app):
    kzt, usd = bank.account("KZT", balance=1000), bank.account("USD")
    entry_id = uuid.uuid4()
    app.execute("insert into journal_entries (id, kind, description, correlation_id, created_at)"
                " values (%s, 'transfer', 'x', '', now())", (entry_id,))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        app.execute("insert into postings (entry_id, account_id, currency, amount_minor, balance_after_minor, created_at)"
                    " values (%s, %s, 'KZT', 5, 0, now())", (entry_id, usd))  # счёт в USD, проводка в KZT
    app.rollback()


def test_frozen_account_cannot_be_posted(bank, app):
    a, frozen = bank.account(balance=100), bank.account(status="frozen")
    with pytest.raises(psycopg.errors.Error) as exc:
        bank.entry([(a, -10), (frozen, 10)])
    assert exc.value.sqlstate == "ZA001"
    app.rollback()


@pytest.mark.parametrize("sql", [
    "update postings set amount_minor = 1 where id = (select max(id) from postings)",
    "delete from postings where id = (select max(id) from postings)",
    "update journal_entries set description = 'x' where id = (select id from journal_entries limit 1)",
    "delete from journal_entries where id = (select id from journal_entries limit 1)",
    "truncate postings",
])
@pytest.mark.parametrize("role", ["app", "owner"])
def test_ledger_is_append_only(bank, role, sql):
    bank.account(balance=5)  # гарантируем, что строки есть
    conn = connect(role)
    try:
        with pytest.raises(psycopg.errors.Error):  # app: нет прав; owner: сработает триггер
            conn.execute(sql)
            conn.commit()
    finally:
        conn.rollback()
        conn.close()


def test_app_cannot_edit_balance_directly(bank, app):
    a = bank.account(balance=100)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute("update accounts set balance_minor = 999999 where id = %s", (a,))
    app.rollback()
    assert bank.balance(a) == 100


def test_app_can_change_status_and_hold(bank, app):
    a = bank.account()
    app.execute("update accounts set status = 'frozen', hold_minor = 0 where id = %s", (a,))
    app.commit()


def test_app_cannot_delete_account(bank, app):
    a = bank.account()
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute("delete from accounts where id = %s", (a,))
    app.rollback()


def test_opposite_transfers_do_not_deadlock_and_conserve_money(bank):
    a, b = bank.account(balance=100_000), bank.account(balance=100_000)
    errors = []

    def worker(src, dst):
        conn = connect("app")
        helper = Bank(conn)
        try:
            for _ in range(40):
                helper.entry([(src, -10), (dst, 10)])
        except Exception as exc:  # deadlock попал бы сюда
            errors.append(repr(exc))
        finally:
            conn.close()

    threads = [threading.Thread(target=worker, args=(a, b) if i % 2 == 0 else (b, a)) for i in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []
    assert bank.balance(a) + bank.balance(b) == 200_000


def test_concurrent_debits_never_overdraw(bank):
    """5 одновременных списаний по 30 с баланса 100: ровно 3 пройдут, остаток 10, минуса нет."""
    a, sink = bank.account(balance=100), bank.account()
    results = []

    def worker():
        conn = connect("app")
        try:
            Bank(conn).entry([(a, -30), (sink, 30)])
            results.append("ok")
        except psycopg.errors.CheckViolation:
            results.append("insufficient")
        finally:
            conn.close()

    threads = [threading.Thread(target=worker) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["insufficient"] * 2 + ["ok"] * 3
    assert bank.balance(a) == 10


def test_balances_equal_sum_of_postings(bank, app):
    """Сверка (reconcile): баланс каждого счёта равен сумме его проводок."""
    a, b = bank.account(balance=500), bank.account()
    bank.entry([(a, -120), (b, 120)])
    bad = app.execute(
        "select a.id from accounts a left join (select account_id, sum(amount_minor) s from postings group by 1) p"
        " on p.account_id = a.id where a.balance_minor <> coalesce(p.s, 0)").fetchall()
    assert bad == []
