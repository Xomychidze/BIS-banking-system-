
import pytest

from py_common.money import (
    Money,
    MoneyError,
    add,
    sub,
    split,
    round_half_up,
    round_half_even,
    split_money,
)


def test_add_minor_units():
    assert add(100, 250) == 350
    assert add(-100, 50) == -50


def test_sub_minor_units():
    assert sub(500, 200) == 300
    assert sub(100, 250) == -150


@pytest.mark.parametrize("value", [1.5, True, "100", None])
def test_add_rejects_invalid_amount(value):
    with pytest.raises(MoneyError):
        add(value, 100)


def test_sub_rejects_invalid_amount():
    with pytest.raises(MoneyError):
        sub(100, False)


@pytest.mark.parametrize(
    "total, parts, expected",
    [
        (100, 3, [34, 33, 33]),
        (10, 2, [5, 5]),
        (0, 3, [0, 0, 0]),
        (-100, 3, [-34, -33, -33]),
        (2, 4, [1, 1, 0, 0]),
    ],
)
def test_split_money_minor_units(total, parts, expected):
    result = split(total, parts)
    assert result == expected
    assert sum(result) == total
    assert len(result) == parts


@pytest.mark.parametrize("parts", [0, -1])
def test_split_rejects_invalid_parts(parts):
    with pytest.raises(MoneyError):
        split(100, parts)


def test_split_rejects_non_integer_total():
    with pytest.raises(MoneyError):
        split(100.5, 3)


@pytest.mark.parametrize(
    "numerator, denominator, expected",
    [
        (5, 2, 3),
        (-5, 2, -3),
        (4, 2, 2),
        (1, 2, 1),
        (-1, 2, -1),
    ],
)
def test_round_half_up(numerator, denominator, expected):
    assert round_half_up(numerator, denominator) == expected


@pytest.mark.parametrize(
    "numerator, denominator, expected",
    [
        (5, 2, 2),
        (7, 2, 4),
        (3, 2, 2),
        (1, 3, 0),
        (2, 3, 1),
        (-5, 2, -2),
    ],
)
def test_round_half_even(numerator, denominator, expected):
    assert round_half_even(numerator, denominator) == expected


@pytest.mark.parametrize("rounding", [round_half_up, round_half_even])
def test_rounding_rejects_zero_denominator(rounding):
    with pytest.raises(MoneyError):
        rounding(100, 0)


@pytest.mark.parametrize("rounding", [round_half_up, round_half_even])
def test_rounding_rejects_non_integer(rounding):
    with pytest.raises(MoneyError):
        rounding(1.5, 2)


def test_split_money_preserves_currency_and_amount():
    original = Money(100, "KZT")

    result = split_money(original, 3)

    assert result == [
        Money(34, "KZT"),
        Money(33, "KZT"),
        Money(33, "KZT"),
    ]
    assert sum(item.amount_minor for item in result) == 100
    assert all(item.currency == "KZT" for item in result)
    assert original == Money(100, "KZT")
