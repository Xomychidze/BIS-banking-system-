import sqlite3
from datetime import date

import pytest


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    connection.executescript("""
        CREATE TABLE accounts (
            id INTEGER PRIMARY KEY,
            client_id INTEGER NOT NULL,
            balance_minor INTEGER NOT NULL
        );

        CREATE TABLE deposits (
            id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES accounts(id),
            principal_minor INTEGER NOT NULL,
            interest_minor INTEGER NOT NULL,
            maturity_date TEXT NOT NULL
        );

        CREATE TABLE payouts (
            id INTEGER PRIMARY KEY,
            deposit_id INTEGER NOT NULL UNIQUE REFERENCES deposits(id),
            account_id INTEGER NOT NULL REFERENCES accounts(id),
            amount_minor INTEGER NOT NULL
        );

        CREATE TABLE notifications (
            id INTEGER PRIMARY KEY,
            payout_id INTEGER NOT NULL UNIQUE REFERENCES payouts(id),
            client_id INTEGER NOT NULL,
            message TEXT NOT NULL
        );

        -- Ағымдағы шотта 20 000 ₸ бар. Барлық сома тиынмен сақталады.
        INSERT INTO accounts VALUES (1, 42, 2000000);

        -- Депозит: 100 000 ₸ негізгі сома + 13 000 ₸ дайын сыйақы.
        INSERT INTO deposits VALUES (7, 1, 10000000, 1300000, '2026-11-11');
    """)

    yield connection
    connection.close()


def pay_matured_deposit(db, deposit_id, today):
    """Мерзімі жеткен депозитті төлеп, клиентке хабарлама жазады."""
    with db:
        deposit = db.execute(
            """
            SELECT d.*, a.client_id
            FROM deposits AS d
            JOIN accounts AS a ON a.id = d.account_id
            WHERE d.id = ?
            """,
            (deposit_id,),
        ).fetchone()

        if deposit is None:
            raise ValueError("Депозит табылмады")

        if today < date.fromisoformat(deposit["maturity_date"]):
            return

        amount = deposit["principal_minor"] + deposit["interest_minor"]

        payout = db.execute(
            """
            INSERT INTO payouts (deposit_id, account_id, amount_minor)
            VALUES (?, ?, ?)
            ON CONFLICT(deposit_id) DO NOTHING
            """,
            (deposit_id, deposit["account_id"], amount),
        )

        if payout.rowcount == 0:
            return  # Бұл депозит бұрын төленген.

        db.execute(
            "UPDATE accounts SET balance_minor = balance_minor + ? WHERE id = ?",
            (amount, deposit["account_id"]),
        )

        tenge, tiyn = divmod(amount, 100)
        formatted = f"{tenge:,}".replace(",", " ") + f",{tiyn:02d}"
        message = f"Депозит мерзімі аяқталды. Шотыңызға {formatted} ₸ түсті."

        db.execute(
            """
            INSERT INTO notifications (payout_id, client_id, message)
            VALUES (?, ?, ?)
            """,
            (payout.lastrowid, deposit["client_id"], message),
        )


def test_money_is_credited_on_maturity_date(db):
    # Бір күн бұрын ақша әлі түспеуі керек.
    pay_matured_deposit(db, 7, date(2026, 11, 10))
    balance = db.execute(
        "SELECT balance_minor FROM accounts WHERE id = 1"
    ).fetchone()[0]
    assert balance == 2_000_000
    assert db.execute("SELECT COUNT(*) FROM notifications").fetchone()[0] == 0

    # Мерзімі келгенде: 20 000 + 100 000 + 13 000 = 133 000 ₸.
    pay_matured_deposit(db, 7, date(2026, 11, 11))
    balance = db.execute(
        "SELECT balance_minor FROM accounts WHERE id = 1"
    ).fetchone()[0]
    assert balance == 13_300_000

    payment = db.execute(
        "SELECT account_id, amount_minor FROM payouts WHERE deposit_id = 7"
    ).fetchone()
    assert tuple(payment) == (1, 11_300_000)


def test_notification_matches_actual_payment(db):
    pay_matured_deposit(db, 7, date(2026, 11, 11))

    # Хабарлама мен нақты төлемді операция ID-і арқылы байланыстырамыз.
    rows = db.execute(
        """
        SELECT n.client_id, n.message, p.amount_minor
        FROM notifications AS n
        JOIN payouts AS p ON p.id = n.payout_id
        WHERE p.deposit_id = 7
        """
    ).fetchall()

    assert len(rows) == 1
    assert rows[0]["client_id"] == 42
    assert rows[0]["amount_minor"] == 11_300_000
    assert rows[0]["message"] == (
        "Депозит мерзімі аяқталды. Шотыңызға 113 000,00 ₸ түсті."
    )


def test_retry_does_not_duplicate_payment_or_notification(db):
    pay_matured_deposit(db, 7, date(2026, 11, 11))
    pay_matured_deposit(db, 7, date(2026, 11, 12))

    balance = db.execute(
        "SELECT balance_minor FROM accounts WHERE id = 1"
    ).fetchone()[0]

    assert balance == 13_300_000
    assert db.execute("SELECT COUNT(*) FROM payouts").fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM notifications").fetchone()[0] == 1