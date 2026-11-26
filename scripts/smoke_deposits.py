"""Депозиты на живых сервисах (сначала: python scripts/dev.py).

    python scripts/smoke_deposits.py

Открытие со счёта, проценты по демо-часам, закрытие (досрочно и в срок), BOLA, лимит 5, идемпотентность.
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
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"raw": raw[:200].decode(errors="replace")}


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name, "" if ok else extra)


def staff_env(extra):
    return {**os.environ, **extra}


def new_client():
    email, pw = f"fr{uuid.uuid4().hex[:8]}@example.com", "correct-horse-battery"
    assert call(ID + "/auth/register", "POST", {"email": email, "password": pw, "full_name": "Test"})[0] == 201
    subprocess.run([sys.executable, "manage.py", "set_kyc", "--email", email, "--status", "approved"],
                   cwd=ROOT / "services" / "identity", check=True, capture_output=True, env=os.environ.copy())
    s, b = call(ID + "/auth/login", "POST", {"email": email, "password": pw})
    return b["access_token"]


def money(n):
    return {"amount_minor": n, "currency": "KZT"}


def key():
    return "k-" + uuid.uuid4().hex


def balance(acc, tok):
    b = call(BK + f"/accounts/{acc}", token=tok)[1]
    return b["balance"]["amount_minor"], b.get("available", {}).get("amount_minor")


op_email = f"op{uuid.uuid4().hex[:6]}@example.com"
subprocess.run([sys.executable, "manage.py", "create_staff", "--email", op_email, "--role", "operator"],
               cwd=ROOT / "services" / "identity", check=True, capture_output=True,
               env=staff_env({"STAFF_PASSWORD": "operator-password-1"}))
op = call(ID + "/auth/login", "POST", {"email": op_email, "password": "operator-password-1"})[1]["access_token"]
CLK = BK + "/demo/clock"
call(CLK + "/reset", "POST", {}, op)

alice, bob = new_client(), new_client()
a = call(BK + "/accounts", "POST", {"currency": "KZT"}, alice)[1]["id"]
call(BK + f"/accounts/{a}/topup", "POST", {"amount": money(1_000_000_00)}, alice, key())
D = BK + "/deposits"
bal = lambda: call(BK + f"/accounts/{a}", token=alice)[1]["balance"]["amount_minor"]

s, r = call(D, "POST", {"account_id": a, "amount": money(100_000_00), "term_days": 30})
check("без токена: 401", s == 401, s)
s, r = call(D, "POST", {"account_id": a, "amount": money(100_000_00), "term_days": 30}, alice)
check("без Idempotency-Key: 4xx", s in (400, 422), (s, r))
k = key()
s, dep = call(D, "POST", {"account_id": a, "amount": money(100_000_00), "term_days": 30}, alice, k)
check("открытие 100 000 ₸ на 30 дней: 201, ставка 8% (800 б.п.)", s == 201 and dep["rate_bps"] == 800 and dep["status"] == "active", (s, dep))
check("баланс счёта уменьшился на сумму вклада", bal() == 900_000_00, bal())
s, dep2 = call(D, "POST", {"account_id": a, "amount": money(100_000_00), "term_days": 30}, alice, k)
check("повтор с тем же ключом: тот же вклад, баланс не изменился", s == 201 and dep2["id"] == dep["id"] and bal() == 900_000_00, (s, dep2))
s, r = call(D, token=alice)
check("GET /deposits: один вклад", s == 200 and [x["id"] for x in r["items"]] == [dep["id"]], r)
s, r = call(D, token=bob)
check("у bob список пуст", s == 200 and r["items"] == [], r)
s, r = call(D + "/" + dep["id"], token=bob)
check("чужой вклад: 404", s == 404, (s, r))
s, r = call(D + "/" + dep["id"] + "/close", "POST", {}, bob, key())
check("чужой вклад нельзя закрыть: 404", s == 404, (s, r))

# проценты по демо-часам: 100 000 ₸ под 8% за 30 дней = 657,53 ₸ -> 65753 тиын (формула из accruals.py)
s, r = call(D + "/" + dep["id"], token=alice)
check("в день открытия проценты 0", r["accrued_interest"]["amount_minor"] == 0 and not r["matured"], r)
call(CLK + "/advance", "POST", {"days": 15}, op)
s, r = call(D + "/" + dep["id"], token=alice)
want15 = (2 * 100_000_00 * 800 * 15 + 10000 * 365) // (2 * 10000 * 365)
check(f"через 15 дней проценты = {want15} тиын", r["accrued_interest"]["amount_minor"] == want15 and not r["matured"], r)

s, early = call(D + "/" + dep["id"] + "/close", "POST", {}, alice, key())
check("досрочное закрытие: вернули только сумму вклада", s == 200 and early["payout"]["amount_minor"] == 100_000_00 and early["status"] == "closed", (s, early))
check("баланс вернулся к 1 000 000 ₸", bal() == 1_000_000_00, bal())
s, r = call(D + "/" + dep["id"] + "/close", "POST", {}, alice, key())
check("закрыть повторно: 409", s == 409, (s, r))

# в срок
s, dep3 = call(D, "POST", {"account_id": a, "amount": money(100_000_00), "term_days": 30}, alice, key())
call(CLK + "/advance", "POST", {"days": 30}, op)
want30 = (2 * 100_000_00 * 800 * 30 + 10000 * 365) // (2 * 10000 * 365)
s, r = call(D + "/" + dep3["id"], token=alice)
check(f"через 30 дней проценты = {want30} тиын, вклад созрел", r["accrued_interest"]["amount_minor"] == want30 and r["matured"], r)
s, r = call(D + "/" + dep3["id"] + "/close", "POST", {}, alice, key())
check("закрытие в срок: вклад + проценты", s == 200 and r["payout"]["amount_minor"] == 100_000_00 + want30, (s, r))
check("баланс = 1 000 000 ₸ + проценты", bal() == 1_000_000_00 + want30, bal())

# ошибки
big = money(2_000_000_00)
s, r = call(D, "POST", {"account_id": a, "amount": big, "term_days": 30}, alice, key())
check("сумма больше 10 000 000 ₸ или баланса: 422", s == 422, (s, r))
s, r = call(D, "POST", {"account_id": a, "amount": money(2_000_000_00 if bal() < 2_000_000_00 else 1), "term_days": 30}, alice, key())
check("нехватка денег или лимит суммы: 422", s == 422, (s, r))
s, r = call(D, "POST", {"account_id": a, "amount": money(bal() + 1_000_00), "term_days": 30}, alice, key())
check("недостаточно средств: 422 insufficient_funds", s == 422 and r["code"] == "insufficient_funds", (s, r))
for bad in (0, 29, 366, "30", 30.5, None, True):
    s, r = call(D, "POST", {"account_id": a, "amount": money(10_000_00), "term_days": bad}, alice, key())
    check(f"term_days={bad!r}: 422", s == 422, (s, r))
s, r = call(D, "POST", {"account_id": a, "amount": money(999_99), "term_days": 30}, alice, key())
check("сумма меньше 1 000 ₸: 422", s == 422, (s, r))
s, r = call(D, "POST", {"account_id": a, "amount": {"amount_minor": 10_000_00, "currency": "USD"}, "term_days": 30}, alice, key())
check("валюта не совпадает со счётом: 422", s == 422 and r["code"] == "currency_mismatch", (s, r))
b_acc = call(BK + "/accounts", "POST", {"currency": "KZT"}, bob)[1]["id"]
s, r = call(D, "POST", {"account_id": b_acc, "amount": money(10_000_00), "term_days": 30}, alice, key())
check("чужой счёт списания: 404", s == 404 and r["code"] == "account_not_found", (s, r))

# лимит 5 активных
ids = []
for i in range(5):
    s, r = call(D, "POST", {"account_id": a, "amount": money(1_000_00), "term_days": 90 + i}, alice, key())
    ids.append(s)
check("пять вкладов открываются", ids == [201] * 5, ids)
s, r = call(D, "POST", {"account_id": a, "amount": money(1_000_00), "term_days": 30}, alice, key())
check("шестой активный: 422 limit_exceeded", s == 422 and r["code"] == "limit_exceeded", (s, r))
call(CLK + "/reset", "POST", {}, op)

print(f"\n{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
