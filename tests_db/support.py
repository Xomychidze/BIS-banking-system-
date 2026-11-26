"""Общие помощники для tests_db. Тесты на НАСТОЯЩЕМ Postgres (без Django): проверяют, что ограничения живут в базе, а не только в коде.

Запуск: сначала `python scripts/dev.py --no-run` (или dev.py), затем `pytest tests_db`.
Если базы нет или миграции не применены, тесты пропускаются. Данные тестов остаются в базе
(проводки неизменяемы, удалить их нельзя): это dev-база, для чистой используйте `dev.py --reset`.
"""
import os
import uuid
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")

ROOT = Path(__file__).resolve().parent.parent


def _env() -> dict:
    cfg = {}
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                k, _, v = line.partition("=")
                cfg[k.strip()] = v.strip().strip("'\"")
    cfg.update({k: v for k, v in os.environ.items() if k in cfg or k.startswith(("DB_", "BANK_"))})
    return cfg


CFG = _env()


def connect(role: str):
    owner = role == "owner"
    user = CFG.get("BANK_DB_OWNER_USER" if owner else "BANK_DB_USER", "bank_owner" if owner else "bank_app")
    password = CFG.get("BANK_DB_OWNER_PASSWORD" if owner else "BANK_DB_PASSWORD", "")
    return psycopg.connect(
        host=CFG.get("DB_HOST", "127.0.0.1"), port=CFG.get("DB_PORT", "5432"),
        dbname=CFG.get("BANK_DB_NAME", "bank"), user=user, password=password, connect_timeout=3,
    )


class Bank:
    """Помощники: создают счета (от имени app, как приложение) и проводят записи SQL-ом."""

    def __init__(self, conn):
        self.conn = conn

    def account(self, currency="KZT", balance=0, status="active", kind="customer"):
        acc_id = uuid.uuid4()
        number = f"T{uuid.uuid4().int % 10**15:015d}"
        self.conn.execute(
            "insert into accounts (id, owner_id, currency, kind, status, number, balance_minor, hold_minor, created_at)"
            " values (%s, %s, %s, %s, %s, %s, 0, 0, now())",
            (acc_id, uuid.uuid4(), currency, kind, status, number),
        )
        self.conn.commit()
        if balance:
            bank = self.account(currency, kind="system")
            self.entry([(bank, -balance), (acc_id, balance)])
        return acc_id

    def entry(self, postings, kind="transfer", commit=True):
        entry_id = uuid.uuid4()
        self.conn.execute(
            "insert into journal_entries (id, kind, description, correlation_id, created_at)"
            " values (%s, %s, 'test', '', now())", (entry_id, kind))
        for acc_id, amount in sorted(postings, key=lambda p: str(p[0])):
            cur = self.conn.execute("select currency from accounts where id = %s", (acc_id,)).fetchone()
            self.conn.execute(
                "insert into postings (entry_id, account_id, currency, amount_minor, balance_after_minor, created_at)"
                " values (%s, %s, %s, %s, 0, now())", (entry_id, acc_id, cur[0], amount))
        if commit:
            self.conn.commit()
        return entry_id

    def balance(self, acc_id):
        self.conn.commit()
        return self.conn.execute("select balance_minor from accounts where id = %s", (acc_id,)).fetchone()[0]


def add_deposit(conn, account_id, owner_id=None, amount=1_000_00, rate=800, term=30, status="active",
                closed_at=None, payout=None, currency="KZT", commit=True):
    """Вставляет строку deposits от имени приложения. Возвращает id."""
    dep_id = uuid.uuid4()
    conn.execute(
        "insert into deposits (id, owner_id, account_id, currency, amount_minor, rate_bps, term_days, opened_at,"
        " status, closed_at, payout_minor, created_at) values (%s,%s,%s,%s,%s,%s,%s,now(),%s,%s,%s,now())",
        (dep_id, owner_id or uuid.uuid4(), account_id, currency, amount, rate, term, status, closed_at, payout),
    )
    if commit:
        conn.commit()
    return dep_id
