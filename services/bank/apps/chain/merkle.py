"""Хэш-цепочка журнала: чистые функции без БД (проверяются юнит-тестами).

Лист = sha256 одной проводки. Корень Меркла = дерево над листьями блока (нечётный узел дублируется).
Хэш блока = sha256(высота | хэш предыдущего | корень | первый id | последний id | число проводок).
Любое изменение суммы, счёта или порядка проводок меняет корень и ломает все хэши дальше по цепочке."""
import hashlib

GENESIS = "0" * 64


def _h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def leaf_hash(posting_id: int, entry_id, account_id, currency: str, amount_minor: int) -> str:
    return _h(f"posting|{posting_id}|{entry_id}|{account_id}|{currency}|{amount_minor}")


def _pair(a: str, b: str) -> str:
    return _h(f"node|{a}|{b}")


def merkle_root(leaves: list[str]) -> str:
    if not leaves:
        return _h("empty")
    level = list(leaves)
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [_pair(level[i], level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def merkle_proof(leaves: list[str], index: int) -> list[dict]:
    """Путь от листа к корню: [{hash, side}], side = с какой стороны брат ('left' | 'right')."""
    proof, level, i = [], list(leaves), index
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        sibling = i ^ 1
        proof.append({"hash": level[sibling], "side": "left" if sibling < i else "right"})
        level = [_pair(level[k], level[k + 1]) for k in range(0, len(level), 2)]
        i //= 2
    return proof


def verify_proof(leaf: str, proof: list[dict], root: str) -> bool:
    cur = leaf
    for step in proof:
        cur = _pair(step["hash"], cur) if step["side"] == "left" else _pair(cur, step["hash"])
    return cur == root


def block_hash(height: int, prev_hash: str, root: str, first_id: int, last_id: int, count: int) -> str:
    return _h(f"block|{height}|{prev_hash}|{root}|{first_id}|{last_id}|{count}")
