import pytest
from py_common.money import Money, MoneyError

from apps.fx.convert import RateNotFound, convert, convert_with_rates


def test_half_even_examples():
    assert convert(Money(250, "USD"), "KZT", 10_000) == Money(2, "KZT")
    assert convert(Money(350, "USD"), "KZT", 10_000) == Money(4, "KZT")


def test_exact_rate():
    # 100.00 USD по 450.5 KZT = 45 050.00 KZT
    assert convert(Money(10_000, "USD"), "KZT", 450_500_000) == Money(4_505_000, "KZT")


def test_zero_amount():
    assert convert(Money(0, "USD"), "KZT", 450_000_000) == Money(0, "KZT")


def test_negative_amounts_half_even():
    assert convert(Money(-250, "USD"), "KZT", 10_000) == Money(-2, "KZT")
    assert convert(Money(-350, "USD"), "KZT", 10_000) == Money(-4, "KZT")


def test_custom_scale():
    assert convert(Money(1000, "USD"), "KZT", 450, scale=1) == Money(450_000, "KZT")


def test_bad_rate():
    with pytest.raises(MoneyError):
        convert(Money(100, "USD"), "KZT", 0)
    with pytest.raises(MoneyError):
        convert(Money(100, "USD"), "KZT", 1.5)


def test_unknown_currency():
    with pytest.raises(MoneyError):
        convert(Money(100, "USD"), "XXX", 1_000_000)


def test_same_currency_returns_same():
    m = Money(500, "KZT")
    assert convert_with_rates(m, "KZT", {}) == m


def test_direct_rate_preferred():
    rates = {
        ("USD", "EUR"): 900_000,
        ("USD", "KZT"): 450_000_000,
        ("KZT", "EUR"): 2_000,
    }
    assert convert_with_rates(Money(1000, "USD"), "EUR", rates) == Money(900, "EUR")


def test_cross_through_kzt():
    rates = {("USD", "KZT"): 450_000_000, ("KZT", "EUR"): 2_000}
    # 10.01 USD -> 4504.50 KZT -> 9.01 EUR
    assert convert_with_rates(Money(1001, "USD"), "EUR", rates) == Money(901, "EUR")


def test_cross_rounds_each_step_separately():
    rates = {("USD", "KZT"): 450_500_000, ("KZT", "EUR"): 10_000}
    # шаг 1: 0.01 USD * 450.5 = 4.505 KZT -> 450.5 тиын -> 450 (half-even)
    # шаг 2: 450 * 0.01 = 4.5 -> 4 (half-even)
    assert convert_with_rates(Money(1, "USD"), "EUR", rates) == Money(4, "EUR")
    # одним шагом по составному курсу вышло бы 5, а это другой результат
    assert convert(Money(1, "USD"), "EUR", 4_505_000) == Money(5, "EUR")


def test_missing_rate():
    with pytest.raises(RateNotFound):
        convert_with_rates(Money(100, "USD"), "EUR", {("USD", "KZT"): 450_000_000})
    with pytest.raises(RateNotFound):
        convert_with_rates(Money(100, "KZT"), "USD", {})
        