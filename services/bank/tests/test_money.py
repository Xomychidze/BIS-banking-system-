import pytest
from py_common.money import (
    Money,
    MoneyError,
    add,
    round_half_even,
    round_half_up,
    split,
    split_money,
    sub,
)


def test_add_sub():
    assert add(100, 200) == 300
    assert sub(300, 100) == 200


def test_no_float():
    with pytest.raises(MoneyError):
        add(1.5, 2)


def test_split_example():
    assert split(100, 3) == [34, 33, 33]
    assert split(1000, 3) == [334, 333, 333]


def test_split_keeps_sum():
    for total in [0, 1, 7, 100, 999_999, 10**15 + 7]:
        for parts in [1, 2, 3, 7, 10]:
            r = split(total, parts)
            assert sum(r) == total and len(r) == parts
            assert max(r) - min(r) <= 1


def test_split_bad_parts():
    with pytest.raises(MoneyError):
        split(100, 0)


def test_rounding():
    assert round_half_up(5, 2) == 3
    assert round_half_even(5, 2) == 2
    assert round_half_even(7, 2) == 4
    assert round_half_up(1, 3) == 0
    assert round_half_even(2, 3) == 1
    assert round_half_up(0, 5) == 0


def test_split_money():
    parts = split_money(Money(100, "KZT"), 3)
    assert [p.amount_minor for p in parts] == [34, 33, 33]
    assert all(p.currency == "KZT" for p in parts)


def test_split_negative():
    assert split(-100, 3) == [-34, -33, -33]
    assert sum(split(-100, 3)) == -100


def test_split_edge_cases():
    assert split(0, 3) == [0, 0, 0]
    assert split(2, 5) == [1, 1, 0, 0, 0]
    assert split(7, 1) == [7]


def test_round_half_up_negative():
    assert round_half_up(-5, 2) == -3
    assert round_half_up(-4, 3) == -1
    assert round_half_up(-1, 2) == -1


def test_round_half_even_negative():
    assert round_half_even(-5, 2) == -2
    assert round_half_even(-7, 2) == -4
    assert round_half_even(-3, 2) == -2


def test_bool_rejected():
    with pytest.raises(MoneyError):
        add(True, 1)


def test_bad_denominator():
    with pytest.raises(MoneyError):
        round_half_up(1, 0)
    with pytest.raises(MoneyError):
        round_half_even(1, -2)