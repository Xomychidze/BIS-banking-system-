"""Антифрод: чистые правила и решение. Числа в тиынах."""
from datetime import UTC, datetime

import pytest
from apps.fraud.decision import FraudContext, evaluate
from py_common.money import Money


def ctx(amount=100_000_00, age=30, n10=0, n24=0, sum24=0, new=False):
    return FraudContext(amount=Money(amount, "KZT"), sender_account_age_days=age, transfers_last_10min=n10,
                        transfers_last_24h=n24, amount_sum_last_24h_minor=sum24, recipient_is_new=new,
                        occurred_at=datetime(2026, 11, 26, tzinfo=UTC))


def test_обычный_перевод_проходит():
    d = evaluate(ctx())
    assert (d.action, d.score, d.reasons) == ("allow", 0, [])


def test_крупный_перевод_задерживается_с_причиной():
    d = evaluate(ctx(amount=1_000_000_00))
    assert d.action == "flag" and d.score == 40 and d.reasons == ["amount_high"]


def test_чуть_ниже_порога_проходит():
    assert evaluate(ctx(amount=399_999_99)).action == "allow"
    assert evaluate(ctx(amount=400_000_00)).action == "flag"


def test_очень_крупный_отклоняется():
    d = evaluate(ctx(amount=5_000_000_00))
    assert d.action == "deny" and "amount_very_high" in d.reasons


def test_частота_три_за_10_минут_задерживает():
    assert evaluate(ctx(n10=2)).action == "allow"
    d = evaluate(ctx(n10=3))
    assert d.action == "flag" and d.reasons == ["velocity_10min"]


def test_новый_получатель_небольшая_сумма_проходит():
    assert evaluate(ctx(amount=299_999_99, new=True)).action == "allow"


def test_новый_получатель_крупно_само_по_себе_не_задерживает():
    d = evaluate(ctx(amount=300_000_00, new=True))
    assert d.action == "allow" and d.score == 30 and d.reasons == ["new_recipient_large"]


def test_новый_получатель_плюс_крупная_сумма_задерживает():
    d = evaluate(ctx(amount=1_000_000_00, new=True))
    assert d.action == "flag" and d.score == 70 and set(d.reasons) == {"amount_high", "new_recipient_large"}


def test_сумма_за_сутки_выше_лимита():
    d = evaluate(ctx(amount=399_999_99, sum24=2_700_000_00))
    assert d.action == "flag" and d.reasons == ["daily_sum"]


def test_баллы_складываются_и_не_больше_100():
    d = evaluate(ctx(amount=6_000_000_00, n10=5, sum24=9_000_000_00, new=True, age=0))
    assert d.action == "deny" and d.score == 100


def test_новый_счёт_плюс_новый_получатель_небольшая_сумма_проходит():
    d = evaluate(ctx(amount=300_000_00, new=True, age=0))
    assert d.action == "allow" and d.score == 35


def test_демо_сценарий_новый_клиент_первый_крупный_перевод_новому_получателю_задерживается():
    # свежий счёт + новый получатель + 1,5 млн: 40 + 30 + 5 = 75, это задержка, а не отказ
    d = evaluate(ctx(amount=1_500_000_00, new=True, age=0))
    assert d.action == "flag" and d.score == 75
