"""Сквозная проверка денег на живых сервисах (сначала: python scripts/dev.py).

    python scripts/smoke_bank.py

Регистрирует двух клиентов, одобряет KYC (через manage.py set_kyc), открывает счета, пополняет,
переводит, проверяет идемпотентность, защиту чужих данных, выписку, карты и перевод на карту.
Код выхода 1, если что-то упало.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ID, BK = "http://127.0.0.1:8002/api/v1", "http://127.0.0.1:8001/api/v1"
results = []


def call(url, method="GET", body=None, token=None, key=None):
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    if key:
        h["Idempotency-Key"] = key
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None, headers=h)
    try:
        with urllib.request.urlopen(req) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None), r.headers
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw), e.headers
        except ValueError:
            return e.code, {"raw": raw[:200].decode(errors="replace")}, e.headers


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name, "" if ok else extra)
    return ok


def new_client(kyc=True):
    email, pw = f"bank{uuid.uuid4().hex[:8]}@example.com", "correct-horse-battery"
    s, _, _ = call(ID + "/auth/register", "POST", {"email": email, "password": pw, "full_name": "Test"})
    assert s == 201, s
    if kyc:
        subprocess.run([sys.executable, "manage.py", "set_kyc", "--email", email, "--status", "approved"],
                       cwd=ROOT / "services" / "identity", check=True, capture_output=True, env=os.environ.copy())
    s, b, _ = call(ID + "/auth/login", "POST", {"email": email, "password": pw})
    return email, b["access_token"]


def money(n, cur="KZT"):
    return {"amount_minor": n, "currency": cur}


def new_key():
    return "k-" + uuid.uuid4().hex


_, alice = new_client()
_, bob = new_client()
_, nokyc = new_client(kyc=False)

# --- счета
s, a_kzt, _ = call(BK + "/accounts", "POST", {"currency": "KZT"}, alice)
check("alice открывает счёт KZT -> 201", s == 201 and a_kzt["balance"]["amount_minor"] == 0 and a_kzt["status"] == "active", (s, a_kzt))
s, b_kzt, _ = call(BK + "/accounts", "POST", {"currency": "KZT"}, bob)
s, b_usd, _ = call(BK + "/accounts", "POST", {"currency": "USD"}, bob)
s, b, _ = call(BK + "/accounts", "POST", {"currency": "KZT"}, nokyc)
check("без KYC счёт не открыть -> 403 kyc_required", s == 403 and b["code"] == "kyc_required", (s, b))
s, b, _ = call(BK + "/accounts", "POST", {"currency": "DOGE"}, alice)
check("неизвестная валюта -> 422", s == 422, (s, b))
s, b, _ = call(BK + "/accounts", "GET", None, alice)
check("список счетов alice содержит только её счёт", s == 200 and [x["id"] for x in b["items"]] == [a_kzt["id"]], b)
s, b, _ = call(BK + f"/accounts/{b_kzt['id']}", "GET", None, alice)
check("чужой счёт -> 404 account_not_found (BOLA)", s == 404 and b["code"] == "account_not_found", (s, b))
s, b, _ = call(BK + "/accounts")
check("без токена -> 401", s == 401, s)

# --- пополнение
k = new_key()
s, b, _ = call(BK + f"/accounts/{a_kzt['id']}/topup", "POST", {"amount": money(1_000_000)}, alice, k)
check("пополнение 10 000,00 -> 201, баланс 1 000 000", s == 201 and b["balance"]["amount_minor"] == 1_000_000, (s, b))
s, b2, h = call(BK + f"/accounts/{a_kzt['id']}/topup", "POST", {"amount": money(1_000_000)}, alice, k)
check("повтор с тем же ключом: тот же ответ + Idempotent-Replay, деньги не задвоены",
      s == 201 and h.get("Idempotent-Replay") == "true" and b2["balance"]["amount_minor"] == 1_000_000, (s, b2))
s, b, _ = call(BK + f"/accounts/{a_kzt['id']}/topup", "POST", {"amount": money(5)}, alice, k)
check("тот же ключ с другим телом -> 422 idempotency_conflict", s == 422 and b["code"] == "idempotency_conflict", (s, b))
s, b, _ = call(BK + f"/accounts/{a_kzt['id']}/topup", "POST", {"amount": money(5)}, alice)
check("без Idempotency-Key -> 422 idempotency_key_required", s == 422 and b["code"] == "idempotency_key_required", (s, b))
s, b, _ = call(BK + f"/accounts/{b_kzt['id']}/topup", "POST", {"amount": money(1000)}, alice, new_key())
check("пополнить чужой счёт нельзя -> 404", s == 404, (s, b))
s, b, _ = call(BK + f"/accounts/{a_kzt['id']}/topup", "POST", {"amount": {"amount_minor": 10.5, "currency": "KZT"}}, alice, new_key())
check("дробная сумма -> 422 (float запрещён)", s == 422, (s, b))
s, b, _ = call(BK + f"/accounts/{a_kzt['id']}/topup", "POST", {"amount": money(-100)}, alice, new_key())
check("отрицательная сумма -> 422", s == 422, (s, b))

# --- переводы
k = new_key()
tr = {"from_account_id": a_kzt["id"], "to_account_id": b_kzt["id"], "amount": money(250_000), "comment": "за обед"}
s, t1, _ = call(BK + "/transfers", "POST", tr, alice, k)
check("перевод 2 500,00 -> 201 completed", s == 201 and t1["status"] == "completed", (s, t1))
s, t1b, h = call(BK + "/transfers", "POST", tr, alice, k)
check("повтор перевода: тот же id, Idempotent-Replay", s == 201 and t1b["id"] == t1["id"] and h.get("Idempotent-Replay") == "true", (s, t1b))
s, b, _ = call(BK + f"/accounts/{a_kzt['id']}", "GET", None, alice)
check("у отправителя списалось ровно один раз (750 000)", b["balance"]["amount_minor"] == 750_000, b)
s, b, _ = call(BK + f"/accounts/{b_kzt['id']}", "GET", None, bob)
check("у получателя зачислилось 250 000", b["balance"]["amount_minor"] == 250_000, b)
s, b, _ = call(BK + "/transfers", "POST", {**tr, "amount": money(9_999_999_99)}, alice, new_key())
check("перевод больше баланса -> 422 insufficient_funds", s == 422 and b["code"] == "insufficient_funds", (s, b))
k = new_key()
big = {**tr, "amount": money(50_000_000)}
s1, r1, _ = call(BK + "/transfers", "POST", big, alice, k)
s2, r2, h2 = call(BK + "/transfers", "POST", big, alice, k)
check("отказ тоже идемпотентен (тот же отказ, Idempotent-Replay)", s1 == s2 == 422 and h2.get("Idempotent-Replay") == "true", (s1, s2))
s, b, _ = call(BK + "/transfers", "POST", {**tr, "from_account_id": b_kzt["id"], "to_account_id": a_kzt["id"]}, alice, new_key())
check("перевод с ЧУЖОГО счёта -> 404", s == 404, (s, b))
s, b, _ = call(BK + "/transfers", "POST", {**tr, "to_account_id": b_usd["id"]}, alice, new_key())
check("перевод в другую валюту -> 422 currency_mismatch", s == 422 and b["code"] == "currency_mismatch", (s, b))
s, b, _ = call(BK + "/transfers", "POST", {**tr, "to_account_id": a_kzt["id"]}, alice, new_key())
check("перевод самому себе на тот же счёт -> 422", s == 422, (s, b))
s, b, _ = call(BK + "/transfers", "POST", {**tr, "to_account_id": str(uuid.uuid4())}, alice, new_key())
check("несуществующий получатель -> 404", s == 404, (s, b))
s, b, _ = call(BK + "/transfers", "POST", tr, nokyc, new_key())
check("клиент без KYC не может переводить -> 403", s == 403 and b["code"] == "kyc_required", (s, b))
s, b, _ = call(BK + f"/transfers/{t1['id']}", "GET", None, bob)
check("получатель видит перевод", s == 200, (s, b))
s, b, _ = call(BK + f"/transfers/{t1['id']}", "GET", None, nokyc)
check("посторонний не видит перевод -> 404", s == 404, (s, b))

# --- выписка
s, st, _ = call(BK + f"/accounts/{a_kzt['id']}/statement?limit=1", "GET", None, alice)
check("выписка: 1 запись и next_cursor", s == 200 and len(st["items"]) == 1 and st["next_cursor"], (s, st))
s, st2, _ = call(BK + f"/accounts/{a_kzt['id']}/statement?limit=10&cursor={st['next_cursor']}", "GET", None, alice)
kinds = [st["items"][0]["kind"]] + [x["kind"] for x in st2["items"]]
check("выписка: transfer_out затем topup, balance_after сходится", kinds == ["transfer_out", "topup"] and st["items"][0]["balance_after"]["amount_minor"] == 750_000, (kinds, st))

# --- карты
s, card, _ = call(BK + "/cards", "POST", {"account_id": a_kzt["id"], "holder_name": "Alice Test"}, alice)
check("выпуск карты -> 201, pan и cvv показаны один раз", s == 201 and len(card.get("pan", "")) == 16 and len(card.get("cvv", "")) == 3, (s, card))
s, lst, _ = call(BK + "/cards", "GET", None, alice)
check("в списке карт нет pan и cvv", s == 200 and len(lst["items"]) == 1 and "pan" not in lst["items"][0] and "cvv" not in lst["items"][0], lst)
s, b, _ = call(BK + f"/cards/{card['id']}", "GET", None, bob)
check("чужая карта -> 404", s == 404, (s, b))
s, b, _ = call(BK + "/cards", "POST", {"account_id": b_kzt["id"]}, alice)
check("карта на чужой счёт -> 404", s == 404, (s, b))
s, b, _ = call(BK + "/cards", "POST", {"account_id": a_kzt["id"], "holder_name": "No Kyc"}, nokyc)
check("карта без KYC -> 403 kyc_required", s == 403 and b["code"] == "kyc_required", (s, b))

to_card = {"from_account_id": b_kzt["id"], "to_card_number": card["pan"], "amount": money(10_000)}
s, t2, _ = call(BK + "/transfers", "POST", to_card, bob, new_key())
check("перевод по номеру карты -> 201", s == 201 and t2["to_account_id"] == a_kzt["id"], (s, t2))
s, b, _ = call(BK + "/transfers", "POST", {**to_card, "to_card_number": "4111111111111112"}, bob, new_key())
check("неверная карта (не Luhn) -> 404 card_not_found", s == 404 and b["code"] == "card_not_found", (s, b))
s, b, _ = call(BK + "/transfers", "POST", {**to_card, "to_account_id": a_kzt["id"]}, bob, new_key())
check("нельзя указать и карту, и счёт -> 422", s == 422, (s, b))
s, fz, _ = call(BK + f"/cards/{card['id']}/freeze", "POST", {}, alice)
check("заморозка карты", s == 200 and fz["status"] == "frozen", (s, fz))
s, b, _ = call(BK + "/transfers", "POST", to_card, bob, new_key())
check("перевод на замороженную карту -> 404", s == 404, (s, b))
s, b, _ = call(BK + f"/cards/{card['id']}/unfreeze", "POST", {}, alice)
s, b, _ = call(BK + f"/cards/{card['id']}/close", "POST", {}, alice)
s, lst, _ = call(BK + "/cards", "GET", None, alice)
check("закрытая карта пропала из списка", s == 200 and lst["items"] == [], lst)

print(f"\nИТОГ: {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
