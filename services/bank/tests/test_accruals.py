from py_common.money import Money

from apps.lending.accruals import accrue_day, accrue_total

P = Money(1_000_000, "KZT")


def test_first_days():
    got = [accrue_day(P, 1200, day=d).amount_minor for d in (1, 2, 3)]
    assert got == [329, 329, 328]


def test_year_total():
    assert accrue_total(P, 1200, 365).amount_minor == 120000


def test_daily_sum_equals_total():
    s = sum(accrue_day(P, 1200, day=d).amount_minor for d in range(1, 366))
    assert s == 120000

def test_interest_100000_at_12_percent_30_days():
    # 100 000 ₸ = 10 000 000 тиын; 12% годовых; 30 дней -> 98 630 тиын (986,30 ₸)
    assert accrue_total(Money(10_000_000, "KZT"), 1200, 30).amount_minor == 98_630


def test_interest_rounds_half_up():
    # 1 тиын под 100% за 183 дня = 0,5014 -> округляется вверх до 1
    assert accrue_total(Money(1, "KZT"), 10000, 183).amount_minor == 1
    # а за 182 дня 0,4986 -> 0
    assert accrue_total(Money(1, "KZT"), 10000, 182).amount_minor == 0
