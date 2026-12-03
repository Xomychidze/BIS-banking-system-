"""Хэш-цепочка: чистая логика без БД."""
import pytest
from apps.chain import merkle


def _leaves(n):
    return [merkle.leaf_hash(i, f"e{i}", f"a{i}", "KZT", 100 * i - 50) for i in range(1, n + 1)]


def test_root_is_deterministic_and_changes_with_any_posting():
    a = _leaves(7)
    assert merkle.merkle_root(a) == merkle.merkle_root(list(a))
    b = list(a)
    b[3] = merkle.leaf_hash(4, "e4", "a4", "KZT", 351)  # сумма изменена на 1 тиын
    assert merkle.merkle_root(a) != merkle.merkle_root(b)


def test_order_matters():
    a = _leaves(4)
    assert merkle.merkle_root(a) != merkle.merkle_root(list(reversed(a)))


@pytest.mark.parametrize("n", [1, 2, 3, 5, 8, 13])
def test_every_leaf_has_valid_proof(n):
    leaves = _leaves(n)
    root = merkle.merkle_root(leaves)
    for i, leaf in enumerate(leaves):
        assert merkle.verify_proof(leaf, merkle.merkle_proof(leaves, i), root)


def test_proof_of_other_leaf_fails():
    leaves = _leaves(6)
    root = merkle.merkle_root(leaves)
    assert not merkle.verify_proof(leaves[1], merkle.merkle_proof(leaves, 2), root)


def test_block_hash_links_to_previous():
    root = merkle.merkle_root(_leaves(3))
    h1 = merkle.block_hash(1, merkle.GENESIS, root, 1, 3, 3)
    assert h1 != merkle.block_hash(1, "1" * 64, root, 1, 3, 3)
    assert h1 != merkle.block_hash(2, merkle.GENESIS, root, 1, 3, 3)
    assert len(h1) == 64
