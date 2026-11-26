from pathlib import Path

import pytest
import yaml
from jsonschema import Draft4Validator, FormatChecker

from apps.lending.accruals import accrued_total_minor


# 01–12. BIS-тің несие пайызын есептейтін нақты функциясы.
# Сомалар тиынмен берілген. 1200 bps = 12%, 725 bps = 7,25%.
@pytest.mark.parametrize(
    "principal, rate_bps, days, day_count, expected",
    [
        pytest.param(10_000_000, 1200, 0, 365, 0, id="01-zero-days"),
        pytest.param(10_000_000, 0, 30, 365, 0, id="02-zero-rate"),
        pytest.param(0, 1200, 30, 365, 0, id="03-zero-balance"),
        pytest.param(10_000_000, 730, 1, 365, 2_000, id="04-one-day"),
        pytest.param(12_000_000, 1200, 30, 360, 120_000, id="05-base-360"),
        pytest.param(12_000_000, 1200, 30, 365, 118_356, id="06-base-365"),
        pytest.param(10_000_000, 1200, 180, 360, 600_000, id="07-half-year"),
        pytest.param(10_000_000, 1000, 730, 365, 2_000_000, id="08-two-years"),
        pytest.param(104, 1000, 365, 365, 10, id="09-round-down"),
        pytest.param(106, 1000, 365, 365, 11, id="10-round-up"),
        pytest.param(10_000_000, 725, 365, 365, 725_000, id="11-fractional-rate"),
        pytest.param(
            100_000_000_000, 1250, 365, 365, 12_500_000_000,
            id="12-large-balance",
        ),
    ],
)
def test_loan_interest(principal, rate_bps, days, day_count, expected):
    actual = accrued_total_minor(
        principal, rate_bps=rate_bps, days=days, day_count=day_count
    )
    assert actual == expected


# 13–24. Нақты мысалдарды жобаның OpenAPI схемасымен тексеру.
@pytest.fixture(scope="module")
def api_spec():
    project_root = Path(__file__).resolve().parents[1]
    with (project_root / "openapi.yaml").open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def check_payload(api_spec, model, payload, expected_error):
    # Түбірдегі components TransferRequest ішіндегі Money сілтемесін ашады.
    schema = {
        "$ref": f"#/components/schemas/{model}",
        "components": api_spec["components"],
    }
    validator = Draft4Validator(schema, format_checker=FormatChecker())
    errors = list(validator.iter_errors(payload))

    if expected_error is None:
        assert not errors, [error.message for error in errors]
    else:
        assert expected_error in [error.validator for error in errors], (
            f"Күтілген шектеу: {expected_error}. "
            f"Нақты қателер: {[error.message for error in errors]}"
        )


@pytest.mark.parametrize(
    "payload, expected_error",
    [
        pytest.param(
            {"email": "client@example.com", "password": "abcdefghij"},
            None, id="13-password-10-characters",
        ),
        pytest.param(
            {"email": "client@example.com", "password": "abcdefghi"},
            "minLength", id="14-password-9-characters",
        ),
        pytest.param(
            {"password": "abcdefghij"},
            "required", id="15-missing-email",
        ),
        pytest.param(
            {"email": "invalid-email", "password": "abcdefghij"},
            "format", id="16-invalid-email",
        ),
    ],
)
def test_registration_payload(api_spec, payload, expected_error):
    check_payload(api_spec, "RegisterRequest", payload, expected_error)


@pytest.mark.parametrize(
    "amount, currency, expected_error",
    [
        pytest.param(12_345, "KZT", None, id="17-valid-kzt-amount"),
        pytest.param(12.5, "KZT", "type", id="18-fractional-minor-unit"),
        pytest.param("12345", "KZT", "type", id="19-amount-as-text"),
        pytest.param(12_345, "XYZ", "enum", id="20-unknown-currency"),
    ],
)
def test_money_payload(api_spec, amount, currency, expected_error):
    payload = {"amount_minor": amount, "currency": currency}
    check_payload(api_spec, "Money", payload, expected_error)


@pytest.fixture
def transfer():
    return {
        "from_account_id": "11111111-1111-4111-8111-111111111111",
        "to_account_id": "22222222-2222-4222-8222-222222222222",
        "amount": {"amount_minor": 25_000, "currency": "KZT"},
    }


def test_21_transfer_comment_140_characters(api_spec, transfer):
    transfer["comment"] = "а" * 140
    check_payload(api_spec, "TransferRequest", transfer, None)


def test_22_transfer_comment_141_characters(api_spec, transfer):
    transfer["comment"] = "а" * 141
    check_payload(api_spec, "TransferRequest", transfer, "maxLength")


def test_23_transfer_missing_destination(api_spec, transfer):
    del transfer["to_account_id"]
    check_payload(api_spec, "TransferRequest", transfer, "oneOf")


def test_transfer_card_destination(api_spec, transfer):
    del transfer["to_account_id"]
    transfer["to_card_number"] = "4111111111111111"
    check_payload(api_spec, "TransferRequest", transfer, None)


def test_transfer_two_destinations(api_spec, transfer):
    transfer["to_card_number"] = "4111111111111111"
    check_payload(api_spec, "TransferRequest", transfer, "oneOf")


def test_24_transfer_invalid_source_uuid(api_spec, transfer):
    transfer["from_account_id"] = "account-123"
    check_payload(api_spec, "TransferRequest", transfer, "format")