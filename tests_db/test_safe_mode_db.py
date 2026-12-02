"""Правила безопасного режима на уровне Postgres: CHECK, уникальность, лимит 20, нет самого себя, права роли."""
import uuid

import psycopg
import pytest


def _owner(conn, acc):
    return conn.execute("select owner_id from accounts where id = %s", (acc,)).fetchone()[0]


def _add_settings(conn, client=None, limit=100_00):
    client = client or uuid.uuid4()
    conn.execute(
        "insert into safe_mode_settings (client_id, daily_limit_minor, updated_at) values (%s, %s, now())",
        (client, limit),
    )
    conn.commit()
    return client


def _add_recipient(conn, client, acc):
    conn.execute(
        "insert into trusted_recipients (id, client_id, recipient_account_id, created_at) values (%s, %s, %s, now())",
        (uuid.uuid4(), client, acc),
    )
    conn.commit()


# ---- safe_mode_settings
@pytest.mark.parametrize("limit", [0, -1, -500])
def test_limit_must_be_positive(app, limit):
    with pytest.raises(psycopg.errors.CheckViolation):
        _add_settings(app, limit=limit)
    app.rollback()


def test_limit_may_be_null_or_positive(app):
    _add_settings(app, limit=None)
    _add_settings(app, limit=1)


def test_one_settings_row_per_client(app):
    client = _add_settings(app)
    with pytest.raises(psycopg.errors.UniqueViolation):
        _add_settings(app, client=client)
    app.rollback()


def test_app_role_can_change_limit(app):
    client = _add_settings(app, limit=100_00)
    app.execute("update safe_mode_settings set daily_limit_minor = 200_00, updated_at = now() where client_id = %s",
                (client,))
    app.commit()
    assert app.execute("select daily_limit_minor from safe_mode_settings where client_id = %s",
                       (client,)).fetchone()[0] == 200_00


def test_app_role_cannot_change_settings_client(app):
    client = _add_settings(app)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute("update safe_mode_settings set client_id = %s where client_id = %s", (uuid.uuid4(), client))
    app.rollback()


def test_app_role_cannot_delete_settings(app):
    client = _add_settings(app)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute("delete from safe_mode_settings where client_id = %s", (client,))
    app.rollback()


# ---- trusted_recipients
def test_recipient_pair_is_unique(bank, app):
    client, acc = uuid.uuid4(), bank.account()
    _add_recipient(app, client, acc)
    with pytest.raises(psycopg.errors.UniqueViolation):
        _add_recipient(app, client, acc)
    app.rollback()


def test_cannot_add_own_account(bank, app):
    acc = bank.account()
    with pytest.raises(psycopg.errors.Error) as exc:
        _add_recipient(app, _owner(app, acc), acc)
    assert exc.value.sqlstate == "ZS002"
    app.rollback()


def test_recipient_account_must_exist(app):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        _add_recipient(app, uuid.uuid4(), uuid.uuid4())
    app.rollback()


def test_at_most_twenty_recipients_per_client(bank, app):
    client = uuid.uuid4()
    accs = [bank.account() for _ in range(21)]
    for acc in accs[:20]:
        _add_recipient(app, client, acc)
    with pytest.raises(psycopg.errors.Error) as exc:
        _add_recipient(app, client, accs[20])
    assert exc.value.sqlstate == "ZS001"
    app.rollback()
    _add_recipient(app, uuid.uuid4(), accs[20])  # другой клиент не затронут


def test_app_role_can_delete_recipients(bank, app):
    client, acc = uuid.uuid4(), bank.account()
    _add_recipient(app, client, acc)
    app.execute("delete from trusted_recipients where client_id = %s and recipient_account_id = %s", (client, acc))
    app.commit()
    assert app.execute("select count(*) from trusted_recipients where client_id = %s", (client,)).fetchone()[0] == 0
    _add_recipient(app, client, acc)  # после удаления можно добавить снова


@pytest.mark.parametrize("column", ["client_id", "recipient_account_id"])
def test_app_role_cannot_update_recipients(bank, app, column):
    client, acc = uuid.uuid4(), bank.account()
    _add_recipient(app, client, acc)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute(f"update trusted_recipients set {column} = %s where client_id = %s", (uuid.uuid4(), client))
    app.rollback()


@pytest.mark.parametrize("table", ["safe_mode_settings", "trusted_recipients"])
def test_app_role_cannot_truncate(app, table):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute(f"truncate {table}")
    app.rollback()