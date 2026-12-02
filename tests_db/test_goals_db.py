"""Правила целей на уровне Postgres."""
import uuid

import psycopg
import pytest


def add_goal(conn, client=None, target=1000_00, saved=0, status="active", title="Отпуск"):
    gid = uuid.uuid4()
    conn.execute(
        "insert into goals (id, client_id, title, target_minor, saved_minor, target_date, status, created_at)"
        " values (%s,%s,%s,%s,%s,current_date + 30,%s,now())",
        (gid, client or uuid.uuid4(), title, target, saved, status),
    )
    conn.commit()
    return gid


@pytest.mark.parametrize("kw", [{"target": 0}, {"target": -1}, {"saved": -1}, {"target": 100, "saved": 101}])
def test_check_constraints_reject_bad_values(app, kw):
    with pytest.raises(psycopg.errors.CheckViolation):
        add_goal(app, **kw)
    app.rollback()


def test_boundary_values_allowed(app):
    add_goal(app, target=1, saved=0)
    add_goal(app, target=500, saved=500)


def test_unknown_status_rejected(app):
    gid = add_goal(app)
    with pytest.raises(psycopg.errors.CheckViolation):
        app.execute("update goals set status='weird' where id=%s", (gid,))
    app.rollback()


def test_new_goal_must_be_active(app):
    with pytest.raises(psycopg.errors.Error) as exc:
        add_goal(app, status="done")
    assert exc.value.sqlstate == "ZG002"
    app.rollback()


def test_at_most_ten_active_goals(app):
    client = uuid.uuid4()
    ids = [add_goal(app, client=client) for _ in range(10)]
    with pytest.raises(psycopg.errors.Error) as exc:
        add_goal(app, client=client)
    assert exc.value.sqlstate == "ZG001"
    app.rollback()
    add_goal(app, client=uuid.uuid4())  # чужой клиент не затронут
    app.execute("update goals set status='cancelled' where id=%s", (ids[0],))
    app.commit()
    add_goal(app, client=client)  # слот освободился
    with pytest.raises(psycopg.errors.Error) as exc:  # вернуть отменённую в active нельзя при лимите
        app.execute("update goals set status='active' where id=%s", (ids[0],))
    assert exc.value.sqlstate == "ZG001"
    app.rollback()


def test_app_role_can_change_saved_and_status(app):
    gid = add_goal(app, target=1000_00)
    app.execute("update goals set saved_minor=500_00 where id=%s", (gid,))
    app.execute("update goals set saved_minor=1000_00, status='done' where id=%s", (gid,))
    app.commit()


def test_saved_cannot_exceed_target_on_update(app):
    gid = add_goal(app, target=100)
    with pytest.raises(psycopg.errors.CheckViolation):
        app.execute("update goals set saved_minor=101 where id=%s", (gid,))
    app.rollback()


