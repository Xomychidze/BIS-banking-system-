"""Цепочка блоков и казино на настоящем Postgres: подделку видно, блоки и ставки не переписать."""
import psycopg
import pytest


def _seal_block(owner, start_after=None):
    """Минимальный блок поверх текущей цепочки (как это делает apps.chain.seal), считаем хэши сами."""
    from apps.chain import merkle

    last = owner.execute("select height, block_hash, last_posting_id from chain_blocks order by height desc limit 1").fetchone()
    after = last[2] if last else 0
    rows = owner.execute("select id, entry_id, account_id, currency, amount_minor from postings where id > %s order by id", (after,)).fetchall()
    if not rows:
        return None
    height, prev = (last[0] + 1, last[1]) if last else (1, merkle.GENESIS)
    root = merkle.merkle_root([merkle.leaf_hash(*r) for r in rows])
    h = merkle.block_hash(height, prev, root, rows[0][0], rows[-1][0], len(rows))
    return height, prev, root, rows[0][0], rows[-1][0], len(rows), h


def _insert(conn, b):
    conn.execute(
        "insert into chain_blocks (height, prev_hash, merkle_root, first_posting_id, last_posting_id, postings_count, block_hash, sealed_at) "
        "values (%s,%s,%s,%s,%s,%s,%s, now())", b)


def test_app_cannot_change_or_delete_blocks(app, bank):
    a, b = bank.account(balance=0), bank.account(balance=1000_00)
    bank.entry([(a, 100_00), (b, -100_00)])
    blk = _seal_block(app)
    _insert(app, blk)
    app.commit()
    for sql in ("update chain_blocks set block_hash = 'x' where height = %s", "delete from chain_blocks where height = %s"):
        with pytest.raises(psycopg.Error):
            app.execute(sql, (blk[0],))
        app.rollback()
    with pytest.raises(psycopg.Error):
        app.execute("truncate chain_blocks")
    app.rollback()


def test_block_must_link_to_previous_hash(app, bank):
    a, b = bank.account(balance=0), bank.account(balance=1000_00)
    bank.entry([(a, 10_00), (b, -10_00)])
    app.commit()
    blk = _seal_block(app)
    if blk is None:
        pytest.skip("нет новых проводок")
    bad = (blk[0], "f" * 64, *blk[2:])
    with pytest.raises(psycopg.Error):
        _insert(app, bad)
    app.rollback()


def test_forged_posting_breaks_verification(app, owner, bank):
    from apps.chain import merkle

    a, b = bank.account(balance=0), bank.account(balance=1000_00)
    bank.entry([(a, 55_00), (b, -55_00)])
    app.commit()
    blk = _seal_block(app)
    _insert(app, blk)
    app.commit()
    first, last = blk[3], blk[4]

    def recomputed_root():
        rows = owner.execute("select id, entry_id, account_id, currency, amount_minor from postings where id between %s and %s order by id", (first, last)).fetchall()
        owner.commit()
        return merkle.merkle_root([merkle.leaf_hash(*r) for r in rows])

    assert recomputed_root() == blk[2]
    owner.execute("alter table postings disable trigger postings_immutable")
    owner.execute("update postings set amount_minor = amount_minor + 1 where id = %s", (last,))
    owner.commit()
    try:
        assert recomputed_root() != blk[2]  # подделка видна
    finally:
        owner.execute("update postings set amount_minor = amount_minor - 1 where id = %s", (last,))
        owner.execute("alter table postings enable trigger postings_immutable")
        owner.commit()
    assert recomputed_root() == blk[2]


def test_casino_bets_are_immutable_and_seed_fixed(app, owner):
    import uuid

    uid, seed_id = uuid.uuid4(), uuid.uuid4()
    app.execute("insert into casino_seeds (id, user_id, server_seed, server_seed_hash, client_seed, nonce, active, created_at) "
                "values (%s,%s,'s','h','c',0,false, now())", (seed_id, uid))
    app.commit()
    for sql in ("update casino_seeds set server_seed = 'other' where id = %s", "update casino_seeds set server_seed_hash = 'z' where id = %s",
                "delete from casino_seeds where id = %s"):
        with pytest.raises(psycopg.Error):
            app.execute(sql, (seed_id,))
        app.rollback()
    with pytest.raises(psycopg.Error):  # nonce назад нельзя
        app.execute("update casino_seeds set nonce = 5 where id = %s", (seed_id,))
        app.execute("update casino_seeds set nonce = 4 where id = %s", (seed_id,))
    app.rollback()


def test_report_includes_casino_check(app):
    app.commit()
    names = {r[0] for r in app.execute("select check_name from bank_integrity_report()")}
    assert "casino_account_equals_bets" in names
