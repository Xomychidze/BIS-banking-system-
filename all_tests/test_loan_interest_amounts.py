from apps.lending.accruals import accrued_total_minor


# 100 000 теңге = 10 000 000 тиын
PRINCIPAL_MINOR = 10_000_000


def test_full_year_at_13_percent():
    interest = accrued_total_minor(
        PRINCIPAL_MINOR, rate_bps=1300, days=365, day_count=365
    )
    assert interest == 1_300_000  # 13 000,00 ₸


def test_13_percent_for_355_days():
    interest = accrued_total_minor(
        PRINCIPAL_MINOR, rate_bps=1300, days=355, day_count=365
    )
    assert interest == 1_264_384  # 12 643,84 ₸


def test_15_percent_for_352_days():
    interest = accrued_total_minor(
        PRINCIPAL_MINOR, rate_bps=1500, days=352, day_count=365
    )
    assert interest == 1_446_575  # 14 465,75 ₸