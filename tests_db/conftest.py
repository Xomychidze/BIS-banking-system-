"""Фикстуры tests_db (помощники лежат в support.py: имя conftest занято корнем репозитория)."""
import pytest
from support import Bank, connect, psycopg


@pytest.fixture(scope="session", autouse=True)
def _db_ready():
    try:
        with connect("owner") as c:
            ok = c.execute("select to_regclass('public.postings') is not null").fetchone()[0]
    except psycopg.OperationalError as exc:
        pytest.skip(f"Postgres недоступен: {exc}", allow_module_level=False)
    if not ok:
        pytest.skip("миграции bank не применены (python scripts/dev.py --no-run)")


@pytest.fixture
def app():
    conn = connect("app")
    yield conn
    conn.close()


@pytest.fixture
def owner():
    conn = connect("owner")
    yield conn
    conn.close()


@pytest.fixture
def bank(app):
    return Bank(app)
