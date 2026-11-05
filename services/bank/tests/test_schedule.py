from datetime import date

from py_common.money import Money

from apps.lending.schedule import build_schedule

P = Money(1_000_000, "KZT")
START = date(2026, 1, 31)


def test_annuity_principal_sums_to_loan():
    rows = build_schedule(P, 1200, 12, START, "annuity")
    assert sum(r[1].amount_minor for r in rows) == 1_000_000
    assert rows[-1][3].amount_minor == 0
    assert rows[0][2].amount_minor == 10000


def test_differentiated_principal_sums_to_loan():
    rows = build_schedule(P, 1200, 12, START, "differentiated")
    assert sum(r[1].amount_minor for r in rows) == 1_000_000
    assert rows[-1][3].amount_minor == 0


def test_dates_clamped():
    rows = build_schedule(P, 1200, 3, START, "annuity")
    assert [r[0] for r in rows] == [date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)]


def test_zero_rate():
    rows = build_schedule(Money(1200, "KZT"), 0, 12, START, "annuity")
    assert all(r[2].amount_minor == 0 for r in rows)
    assert sum(r[1].amount_minor for r in rows) == 1200


def test_long_loan():
    rows = build_schedule(Money(5_000_000, "KZT"), 1850, 60, START, "annuity")
    assert sum(r[1].amount_minor for r in rows) == 5_000_000