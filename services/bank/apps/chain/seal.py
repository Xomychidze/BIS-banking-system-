"""Запечатывание блоков и проверка цепочки. Проводки читаем сырым SQL (таблица postings принадлежит core)."""
from datetime import UTC

from django.db import connection, transaction
from py_common.problem import ProblemError

from . import merkle
from .models import ChainBlock

LEDGER_LOCK = 8731001  # тот же ключ берёт ledger.post_entry (shared): запечатывание ждёт незавершённые проводки
MAX_BLOCK_POSTINGS = 5000


def _rows(cur, where: str, params: list):
    cur.execute(
        f"SELECT id, entry_id, account_id, currency, amount_minor FROM postings WHERE {where} ORDER BY id", params
    )
    return cur.fetchall()


def _leaves(rows) -> list[str]:
    return [merkle.leaf_hash(r[0], r[1], r[2], r[3], r[4]) for r in rows]


def pending_count() -> int:
    last = ChainBlock.objects.order_by("-height").first()
    with connection.cursor() as cur:
        cur.execute("SELECT count(*) FROM postings WHERE id > %s", [last.last_posting_id if last else 0])
        return cur.fetchone()[0]


def seal() -> ChainBlock | None:
    """Запечатать все новые проводки в блок (или None, если нового нет). Безопасно при гонках."""
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s)", [LEDGER_LOCK])  # эксклюзивно: ждём активные проводки
            last = ChainBlock.objects.order_by("-height").first()
            after = last.last_posting_id if last else 0
            rows = _rows(cur, "id > %s", [after])[:MAX_BLOCK_POSTINGS]
        if not rows:
            return None
        height = (last.height if last else 0) + 1
        prev = last.block_hash if last else merkle.GENESIS
        root = merkle.merkle_root(_leaves(rows))
        first, lastid = rows[0][0], rows[-1][0]
        block = ChainBlock.objects.create(
            height=height, prev_hash=prev, merkle_root=root, first_posting_id=first, last_posting_id=lastid,
            postings_count=len(rows), block_hash=merkle.block_hash(height, prev, root, first, lastid, len(rows)),
        )
    return block


def verify() -> dict:
    """Пересчитать всю цепочку из проводок. ok=false и first_bad_height, если что-то подделано."""
    blocks = list(ChainBlock.objects.order_by("height"))
    prev, bad, problems = merkle.GENESIS, None, []
    with connection.cursor() as cur:
        for b in blocks:
            rows = _rows(cur, "id BETWEEN %s AND %s", [b.first_posting_id, b.last_posting_id])
            root = merkle.merkle_root(_leaves(rows))
            expected = merkle.block_hash(b.height, prev, root, b.first_posting_id, b.last_posting_id, len(rows))
            why = []
            if b.prev_hash != prev:
                why.append("разорвана ссылка на предыдущий блок")
            if len(rows) != b.postings_count:
                why.append(f"число проводок {len(rows)} вместо {b.postings_count}")
            if root != b.merkle_root:
                why.append("корень Меркла не совпадает: проводки изменены")
            if expected != b.block_hash:
                why.append("хэш блока не совпадает")
            if why and bad is None:
                bad = b.height
            if why:
                problems.append({"height": b.height, "problems": why})
            prev = b.block_hash
    head = blocks[-1] if blocks else None
    return {"ok": bad is None, "blocks_checked": len(blocks), "first_bad_height": bad, "problems": problems[:10],
            "head_hash": head.block_hash if head else merkle.GENESIS, "head_height": head.height if head else 0}


def proof_for_entry(entry_id) -> dict:
    """Доказательство: проводки операции входят в блок, и блок входит в цепочку."""
    seal()
    with connection.cursor() as cur:
        cur.execute("SELECT id FROM postings WHERE entry_id = %s ORDER BY id", [entry_id])
        ids = [r[0] for r in cur.fetchall()]
        if not ids:
            raise ProblemError("not_found", "Операция не найдена", 404)
        block = ChainBlock.objects.filter(first_posting_id__lte=ids[0], last_posting_id__gte=ids[0]).first()
        if block is None:
            raise ProblemError("not_found", "Операция ещё не запечатана", 404)
        rows = _rows(cur, "id BETWEEN %s AND %s", [block.first_posting_id, block.last_posting_id])
    leaves = _leaves(rows)
    pos = {r[0]: i for i, r in enumerate(rows)}
    items = []
    for pid in ids:
        i = pos[pid]
        proof = merkle.merkle_proof(leaves, i)
        items.append({"posting_id": pid, "leaf_hash": leaves[i], "merkle_path": proof,
                      "verified": merkle.verify_proof(leaves[i], proof, block.merkle_root)})
    return {
        "entry_id": str(entry_id),
        "block": {"height": block.height, "block_hash": block.block_hash, "prev_hash": block.prev_hash,
                  "merkle_root": block.merkle_root, "postings_count": block.postings_count,
                  "sealed_at": block.sealed_at.astimezone(UTC).isoformat().replace("+00:00", "Z")},
        "postings": items,
        "verified": all(i["verified"] for i in items),
    }
