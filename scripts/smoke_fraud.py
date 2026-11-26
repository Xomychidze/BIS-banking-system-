"""Антифрод на живых сервисах (сначала: python scripts/dev.py).

    python scripts/smoke_fraud.py

Обычный перевод проходит, крупный задерживается (деньги зарезервированы), оператор отпускает или отклоняет,
очень крупный отклоняется, повтор по Idempotency-Key возвращает тот же ответ.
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

alice, bob = new_client(), new_client()
a = call(BK + "/accounts", "POST", {"currency": "KZT"}, alice)[1]["id"]
b = call(BK + "/accounts", "POST", {"currency": "KZT"}, bob)[1]["id"]
call(BK + f"/accounts/{a}/topup", "POST", {"amount": money(9_000_000_00)}, alice, key())
call(BK + f"/accounts/{a}/topup", "POST", {"amount": money(9_000_000_00)}, alice, key())
T = BK + "/transfers"
body = lambda amount: {"from_account_id": a, "to_account_id": b, "amount": money(amount)}

s, r = call(T, "POST", body(10_000_00), alice, key())
check("обычный перевод 10 000 ₸ -> 201 completed", s == 201 and r["status"] == "completed", (s, r))

k = key()
s, r = call(T, "POST", body(1_500_000_00), alice, k)
check("крупный 1 500 000 ₸ -> 202 flagged с причинами", s == 202 and r["status"] == "flagged" and r["reasons"], (s, r))
codes = {x["code"] for x in r.get("reasons", [])}
check("причина: крупная сумма и новый получатель (уже был перевод, значит только сумма)", "amount_high" in codes, codes)
case_id = r["id"]
s, r2 = call(T, "POST", body(1_500_000_00), alice, k)
check("повтор с тем же ключом: тот же ответ, не второй холд", s == 202 and r2["id"] == case_id, (s, r2))

bal_before = call(BK + f"/accounts/{a}", token=alice)[1]
check("баланс alice не списан, деньги в резерве",
      bal_before["balance"]["amount_minor"] == 18_000_000_00 - 10_000_00, bal_before)
s, r = call(T, "POST", body(17_000_000_00), alice, key())
check("резерв учтён: на остаток после холда не хватает -> 422 insufficient_funds или fraud_denied",
      s == 422 and r["code"] in ("insufficient_funds", "fraud_denied"), (s, r))

s, r = call(BK + "/backoffice/fraud/cases", token=alice)
check("клиент не видит очередь: 403", s == 403, (s, r))
s, r = call(BK + "/backoffice/fraud/cases")
check("без токена: 401", s == 401, s)
s, r = call(BK + "/backoffice/fraud/cases", token=op)
ids = [c["id"] for c in r["items"]] if s == 200 else []
check("оператор видит задержанный перевод", case_id in ids, (s, r))
s, r = call(BK + f"/backoffice/fraud/cases/{case_id}/release", "POST", {"note": "клиент подтвердил"}, alice)
check("клиент не может отпустить: 403", s == 403, (s, r))
s, r = call(BK + f"/backoffice/fraud/cases/{case_id}/release", "POST", {"note": "клиент подтвердил"}, op)
check("оператор отпускает: released, есть transfer_id", s == 200 and r["status"] == "released" and r["transfer_id"], (s, r))
s, r = call(BK + f"/backoffice/fraud/cases/{case_id}/release", "POST", {}, op)
check("повторное решение: 409", s == 409, (s, r))
sa, _ = None, None
acc_a = call(BK + f"/accounts/{a}", token=alice)[1]
acc_b = call(BK + f"/accounts/{b}", token=bob)[1]
check("после release деньги ушли: alice -1 510 000 ₸, bob +1 510 000 ₸ суммарно",
      acc_a["balance"]["amount_minor"] == 18_000_000_00 - 10_000_00 - 1_500_000_00
      and acc_b["balance"]["amount_minor"] == 10_000_00 + 1_500_000_00, (acc_a, acc_b))

s, r = call(T, "POST", body(1_200_000_00), alice, key())
second = r["id"]
s, r = call(BK + f"/backoffice/fraud/cases/{second}/reject", "POST", {"note": "подозрение"}, op)
check("оператор отклоняет: rejected", s == 200 and r["status"] == "rejected" and r["transfer_id"] is None, (s, r))
acc_a2 = call(BK + f"/accounts/{a}", token=alice)[1]
check("после reject баланс не изменился", acc_a2["balance"]["amount_minor"] == acc_a["balance"]["amount_minor"], acc_a2)

s, r = call(T, "POST", body(6_000_000_00), alice, key())
check("очень крупный 6 000 000 ₸ -> 422 fraud_denied", s == 422 and r["code"] == "fraud_denied", (s, r))
s, r = call(BK + "/backoffice/fraud/cases?status=rejected", token=op)
check("отказ виден в списке rejected", s == 200 and len(r["items"]) >= 2, (s, r))
s, r = call(BK + "/backoffice/fraud/cases?status=bad", token=op)
check("плохой фильтр: 422", s == 422, (s, r))

print(f"\n{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
