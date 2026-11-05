import pytest

from apps.lending.scoring import score_application


def test_approve():
    score, decision, reasons = score_application(500_000, 50_000, 600_000, 12, 30)
    assert decision == "approve" and score >= 70 and reasons == []


def test_reject_with_top3_reasons():
    _, decision, reasons = score_application(100_000, 80_000, 5_000_000, 12, 65)
    assert decision == "reject"
    assert reasons == ["very_high_debt_load", "installment_too_large", "age_out_of_range"]


def test_no_income_rejected():
    assert score_application(0, 0, 1000, 12, 30) == (0, "reject", ["no_income"])


def test_underage_rejected():
    assert score_application(500_000, 0, 1000, 12, 17)[1] == "reject"


def test_bad_term():
    with pytest.raises(ValueError):
        score_application(500_000, 0, 1000, 0, 30)


def test_boundaries_are_ints():
    score, _, _ = score_application(500_000, 150_000, 600_000, 12, 30)
    assert isinstance(score, int)


def test_manual_decision():
    assert score_application(500_000, 250_000, 600_000, 12, 65) == (
        50,
        "manual",
        ["age_out_of_range"],
    )


def test_negative_obligations():
    with pytest.raises(ValueError):
        score_application(500_000, -1, 1000, 12, 30)