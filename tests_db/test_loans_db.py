"""Правила кредитов на уровне Postgres: каждое правило нарушается и даёт ошибку."""
import uuid

import psycopg
import pytest


def add_loan(conn, account_id, client_id=None, amount=1_000_00, rate=1200, term=12, status="active", currency="KZT"):
    loan_id = uuid.uuid4()
    conn.execute(
        "insert into loans (id, client_id, account_id, currency, amount_minor, rate_bps, term_months, issued_at, status, created_at)"
        " values (%s,%s,%s,%s,%s,%s,%s,now(),%s,now())",
        (loan_id, client_id or uuid.uuid4(), account_id, currency, amount, rate, term, status),
    )
    conn.commit()
    return loan_id


def add_payment(conn, loan_id, number=1, principal=100_00, interest=10_00, status="pending", paid_at=None):
    pid = uuid.uuid4()
    conn.execute(
        "insert into loan_payments (id, loan_id, number, due_date, principal_minor, interest_minor, status, paid_at)"
        " values (%s,%s,%s,current_date,%s,%s,%s,%s)",
        (pid, loan_id, number, principal, interest, status, paid_at),
    )
    conn.commit()
    return pid


@pytest.mark.parametrize("kw", [
    {"amount": 0}, {"amount": -5},
    {"rate": -1}, {"rate": 10001},
    {"term": 0}, {"term": 61}, {"term": -3},
])
def test_check_constraints_reject_bad_values(bank, app, kw):
    acc = bank.account()
    with pytest.raises(psycopg.errors.CheckViolation):
        add_loan(app, acc, **kw)
    app.rollback()


def test_boundary_values_are_allowed(bank, app):
    acc = bank.account()
    add_loan(app, acc, rate=0, term=1, amount=1)
    add_loan(app, acc, rate=10000, term=60)


def test_unknown_status_is_rejected(bank, app):
    acc = bank.account()
    loan = add_loan(app, acc)
    with pytest.raises(psycopg.errors.CheckViolation):
        app.execute("update loans set status = 'weird' where id = %s", (loan,))
    app.rollback()


def test_new_loan_must_be_active(bank, app):
    with pytest.raises(psycopg.errors.Error) as exc:
        add_loan(app, bank.account(), status="paid")
    assert exc.value.sqlstate == "ZL002"
    app.rollback()


def test_foreign_key_to_account(app):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        add_loan(app, uuid.uuid4())
    app.rollback()


def test_currency_must_match_account(bank, app):
    acc = bank.account("KZT")
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        add_loan(app, acc, currency="USD")
    app.rollback()


def test_at_most_three_active_loans_per_client(bank, app):
    acc, client = bank.account(), uuid.uuid4()
    ids = [add_loan(app, acc, client_id=client) for _ in range(3)]
    with pytest.raises(psycopg.errors.Error) as exc:
        add_loan(app, acc, client_id=client)
    assert exc.value.sqlstate == "ZL001"
    app.rollback()
    add_loan(app, acc, client_id=uuid.uuid4())  # чужой клиент не затронут
    app.execute("update loans set status='paid' where id=%s", (ids[0],))
    app.commit()
    add_loan(app, acc, client_id=client)  # после погашения слот свободен


# ---- loan_payments
def test_payment_number_unique_within_loan(bank, app):
    loan = add_loan(app, bank.account())
    add_payment(app, loan, number=1)
    with pytest.raises(psycopg.errors.UniqueViolation):
        add_payment(app, loan, number=1)
    app.rollback()
    other = add_loan(app, bank.account())
    add_payment(app, other, number=1)  # в другом кредите тот же номер можно


def test_payment_number_must_be_positive(bank, app):
    loan = add_loan(app, bank.account())
    with pytest.raises(psycopg.errors.CheckViolation):
        add_payment(app, loan, number=0)
    app.rollback()


def test_payment_amounts_not_negative(bank, app):
    loan = add_loan(app, bank.account())
    for kw in ({"principal": -1}, {"interest": -1}):
        with pytest.raises(psycopg.errors.CheckViolation):
            add_payment(app, loan, **kw)
        app.rollback()


def test_payment_status_valid_and_paid_needs_paid_at(bank, app):
    loan = add_loan(app, bank.account())
    with pytest.raises(psycopg.errors.CheckViolation):
        add_payment(app, loan, status="weird")
    app.rollback()
    with pytest.raises(psycopg.errors.CheckViolation):
        add_payment(app, loan, status="paid")  # без paid_at
    app.rollback()


def test_payment_loan_must_exist(app):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        add_payment(app, uuid.uuid4())
    app.rollback()


def test_payments_principal_not_more_than_loan(bank, app):
    loan = add_loan(app, bank.account(), amount=1_000_00)
    add_payment(app, loan, number=1, principal=1_000_00, interest=0)
    with pytest.raises(psycopg.errors.Error) as exc:
        add_payment(app, loan, number=2, principal=1, interest=0)
    assert exc.value.sqlstate == "ZL004"
    app.rollback()


def test_payments_interest_not_more_than_allowed(bank, app):
    # 1000.00 ₸, 12% годовых, 12 месяцев: проценты ~120.00 (+12 тиын запас на округления)
    loan = add_loan(app, bank.account(), amount=1_000_00, rate=1200, term=12)
    with pytest.raises(psycopg.errors.Error) as exc:
        add_payment(app, loan, number=1, principal=100_00, interest=200_00)
    assert exc.value.sqlstate == "ZL004"
    app.rollback()
    add_payment(app, loan, number=1, principal=100_00, interest=120_00)  # в пределах


def test_paid_payment_is_immutable(bank, app):
    loan = add_loan(app, bank.account())
    pid = add_payment(app, loan)
    app.execute("update loan_payments set status='paid', paid_at=now() where id=%s", (pid,))
    app.commit()
    with pytest.raises(psycopg.errors.Error) as exc:
        app.execute("update loan_payments set status='overdue', paid_at=null where id=%s", (pid,))
    assert exc.value.sqlstate == "ZL003"
    app.rollback()


# ---- права роли приложения
def test_app_role_cannot_delete_loans(bank, app):
    loan = add_loan(app, bank.account())
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute("delete from loans where id = %s", (loan,))
    app.rollback()


def test_app_role_cannot_delete_payments(bank, app):
    pid = add_payment(app, add_loan(app, bank.account()))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute("delete from loan_payments where id = %s", (pid,))
    app.rollback()


@pytest.mark.parametrize("column,value", [("amount_minor", 1), ("rate_bps", 1), ("term_months", 5),
                                          ("client_id", uuid.uuid4()), ("account_id", uuid.uuid4())])
def test_app_role_cannot_change_loan_terms(bank, app, column, value):
    loan = add_loan(app, bank.account())
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute(f"update loans set {column} = %s where id = %s", (value, loan))
    app.rollback()


@pytest.mark.parametrize("column,value", [("principal_minor", 1), ("interest_minor", 1), ("number", 9)])
def test_app_role_cannot_change_payment_terms(bank, app, column, value):
    pid = add_payment(app, add_loan(app, bank.account()))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute(f"update loan_payments set {column} = %s where id = %s", (value, pid))
    app.rollback()


@pytest.mark.parametrize("table", ["loans", "loan_payments"])
def test_app_role_cannot_truncate(app, table):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute(f"truncate {table}")
    app.rollback()