from pathlib import Path
from types import SimpleNamespace

import django
import pytest
import yaml
from django.conf import settings
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.lending.accruals import accrued_total_minor
from py_common.correlation import HEADER, CorrelationIdMiddleware
from py_common.money import (
    CURRENCY_EXPONENT,
    Money,
    add,
    round_half_even,
    round_half_up,
    split,
    split_money,
    sub,
)

if not settings.configured:
    settings.configure(
        SECRET_KEY="test-suite-50-secret",
        REST_FRAMEWORK={},
        INSTALLED_APPS=[],
        USE_I18N=False,
    )

django.setup()

from py_common.problem import ProblemError, _body, problem_exception_handler

ROOT = Path(__file__).resolve().parents[1]


# --- 1. Money және helpers тестілері (15 тест) ---
# Тест 01–05: Бага хэмжээг (minor units) эерэг, сөрөг болон тэг утгуудаар зөв нэмж байгааг шалгана.
@pytest.mark.parametrize(
    "a, b, expected",
    [
        (0, 0, 0),
        (1, 2, 3),
        (10_000, 25_000, 35_000),
        (-500, 1_500, 1_000),
        (-200, -300, -500),
    ],
)
def test_01_to_05_add_minor_units(a, b, expected):
    assert add(a, b) == expected


# Тест 06–10: Бага хэмжээг (minor units) хасах үйлдэл тэг, эерэг болон сөрөг үлдэгдэлтэй үед зөв ажиллаж буйг шалгана.
@pytest.mark.parametrize(
    "a, b, expected",
    [
        (1_000, 400, 600),
        (400, 1_000, -600),
        (0, 0, 0),
        (-100, -50, -50),
        (250, 250, 0),
    ],
)
def test_06_to_10_sub_minor_units(a, b, expected):
    assert sub(a, b) == expected


# Тест 11–15: Мөнгөн дүнг хэд хэдэн хэсэгт хуваахад хэсгийн тоо болон нийлбэр нь анхны дүнтэй тэнцүү байгааг шалгана.
@pytest.mark.parametrize(
    "total, parts, expected_len",
    [
        (1_000, 2, 2),
        (1_000, 5, 5),
        (7, 3, 3),
        (0, 4, 4),
        (-10, 2, 2),
    ],
)
def test_11_to_15_split_sum_and_length(total, parts, expected_len):
    res = split(total, parts)
    assert len(res) == expected_len
    assert sum(res) == total


# --- 2. Дөңгелектеу (round_half_up / round_half_even) тестілері (10 тест) ---
# Тест 16–20: Дунд утгыг дээш тоймлох (round_half_up) дүрэм эерэг, сөрөг ба тэг бутархайд зөв ажиллаж буйг шалгана.
@pytest.mark.parametrize(
    "num, den, expected",
    [
        (1, 4, 0),
        (3, 4, 1),
        (10, 3, 3),
        (-3, 2, -2),
        (0, 5, 0),
    ],
)
def test_16_to_20_round_half_up_cases(num, den, expected):
    assert round_half_up(num, den) == expected


# Тест 21–25: Банкны тэгш тоо руу тоймлох (round_half_even) дүрэм эерэг ба сөрөг утгуудад зөв ажиллаж буйг шалгана.
@pytest.mark.parametrize(
    "num, den, expected",
    [
        (1, 2, 0),
        (2, 2, 1),
        (9, 2, 4),
        (11, 2, 6),
        (-1, 2, 0),
    ],
)
def test_21_to_25_round_half_even_cases(num, den, expected):
    assert round_half_even(num, den) == expected


# --- 3. Несие пайызы (accrued_total_minor) тестілері (10 тест) ---
# Тест 26–35: Зээлийн хуримтлагдсан хүүг өөр өөр үндсэн дүн, хүүгийн суурь цэг (bps), хоног ба суурь жилд зөв бодож буйг шалгана.
@pytest.mark.parametrize(
    "principal, rate_bps, days, day_count, expected",
    [
        (10_000_000, 1300, 0, 365, 0),
        (10_000_000, 1200, 365, 365, 1_200_000),
        (10_000_000, 1200, 360, 360, 1_200_000),
        (5_000_000, 1000, 73, 365, 100_000),
        (1_000_000, 1500, 1, 365, 411),
        (20_000_000, 800, 90, 360, 400_000),
        (10_000_000, 500, 182, 365, 249_315),
        (10_000_000, 500, 183, 365, 250_685),
        (1, 1000, 365, 365, 0),
        (50_000_000, 1400, 30, 365, 575_342),
    ],
)
def test_26_to_35_accrued_interest_cases(principal, rate_bps, days, day_count, expected):
    assert (
        accrued_total_minor(
            principal, rate_bps=rate_bps, days=days, day_count=day_count
        )
        == expected
    )


# --- 4. CorrelationIdMiddleware тестілері (5 тест) ---
# Тест 36–40: Хүсэлтийн хяналтын дугаар (correlation_id) хүсэлт, боловсруулалт болон хариуны толгойд ижил хэвээр хадгалагдаж буйг шалгана.
@pytest.mark.parametrize(
    "incoming_id",
    ["req-001", "abc-xyz-999", "trace-id-777", "id-1", "corr-12345"],
)
def test_36_to_40_correlation_id_roundtrip(incoming_id):
    req = SimpleNamespace(headers={HEADER: incoming_id})
    mw = CorrelationIdMiddleware(lambda r: {"seen": r.correlation_id})
    resp = mw(req)
    assert req.correlation_id == incoming_id
    assert resp[HEADER] == incoming_id
    assert resp["seen"] == incoming_id


# --- 5. Problem handler тестілері (5 тест) ---
# Тест 41–45: Төрөл бүрийн алдааны үед HTTP статус, алдааны код болон correlation_id зөв буцаж байгааг шалгана.
@pytest.mark.parametrize(
    "exc, status, code",
    [
        (ValidationError("bad field"), 422, "validation_error"),
        (NotFound("not found"), 404, "not_found"),
        (PermissionDenied("forbidden"), 403, "forbidden"),
        (
            ProblemError("limit_exceeded", "Limit exceeded", 422, "Daily limit reached"),
            422,
            "limit_exceeded",
        ),
        (ValueError("plain value error"), 500, "internal_error"),
    ],
)
def test_41_to_45_problem_handler_matrix(exc, status, code):
    req = SimpleNamespace(correlation_id="corr-50")
    resp = problem_exception_handler(exc, {"request": req})
    if status is None:
        assert resp is None
    else:
        assert resp is not None
        assert resp.status_code == status
        assert resp.data["code"] == code
        assert resp.data["correlation_id"] == "corr-50"


# --- 6. OpenAPI құжаты және Money/Currency Exponent тестілері (5 тест) ---
# Тест 46: OpenAPI техникийн тодорхойлолтын файл оршин байгаа бөгөөд ачаалж уншигдаж буйг шалгана.
def test_46_openapi_yaml_exists_and_loads():
    spec_path = ROOT / "openapi.yaml"
    assert spec_path.exists()
    data = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    assert "openapi" in data
    assert "paths" in data


# Тест 47: OpenAPI файл дотор components болон schemas хэсгүүд тодорхойлогдсон эсэхийг шалгана.
def test_47_openapi_has_components_schemas():
    spec_path = ROOT / "openapi.yaml"
    data = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    assert "components" in data
    assert "schemas" in data["components"]


# Тест 48: Валютын бутархайн зэрэгт (CURRENCY_EXPONENT) KZT валют 2 оронтойгоор бүртгэгдсэн эсэхийг шалгана.
def test_48_currency_exponent_has_kzt():
    assert "KZT" in CURRENCY_EXPONENT
    assert CURRENCY_EXPONENT["KZT"] == 2


# Тест 49: Money объектийг хэсэглэн хуваахад хэсгүүдийн нийлбэр болон валютын төрөл анхны мөнгөтэй таарч буйг шалгана.
def test_49_split_money_total_equals_original():
    m = Money(1_000, "KZT")
    parts = split_money(m, 4)
    assert sum(p.amount_minor for p in parts) == 1_000
    assert all(p.currency == "KZT" for p in parts)


# Тест 50: Хүсэлт байхгүй үед алдааны биед нэмэлт талбар ба хоосон correlation_id зөв үүсэж буйг шалгана.
def test_50_problem_body_extra_fields_and_missing_request():
    body = _body(
        None,
        422,
        "Unprocessable",
        "invalid_state",
        detail="Cannot close account",
        extra={"account_id": 99},
    )
    assert body["correlation_id"] == ""
    assert body["status"] == 422
    assert body["code"] == "invalid_state"
    assert body["account_id"] == 99