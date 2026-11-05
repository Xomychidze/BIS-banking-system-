
import pytest

from py_common.money import Money, MoneyError


def test_money_addition():
    result = Money(1000, "KZT") + Money(500, "KZT")
    assert result == Money(1500, "KZT")


def test_money_subtraction():
    result = Money(1000, "KZT") - Money(300, "KZT")
    assert result == Money(700, "KZT")


def test_currency_mismatch():
    with pytest.raises(MoneyError, match="currency mismatch"):
        Money(1000, "KZT") + Money(500, "USD")


@pytest.mark.parametrize("amount", [10.5, True, "100"])
def test_invalid_amount(amount):
    with pytest.raises(MoneyError, match="amount_minor must be int"):
        Money(amount, "KZT")


def test_unknown_currency():
    with pytest.raises(MoneyError, match="unknown currency"):
        Money(100, "GBP")


def test_is_zero():
    assert Money(0, "KZT").is_zero() is True
    assert Money(1, "KZT").is_zero() is False


def test_negation():
    assert -Money(500, "KZT") == Money(-500, "KZT")


def test_money_is_immutable():
    with pytest.raises(AttributeError):
        Money(100, "KZT").amount_minor = 200
