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