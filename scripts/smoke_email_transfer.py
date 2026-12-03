"""Перевод по email на живых сервисах (сначала: python scripts/dev.py).

    python scripts/smoke_email_transfer.py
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


def new_client(kyc="approved", with_email=False):
    email, pw = f"fr{uuid.uuid4().hex[:8]}@example.com", "correct-horse-battery"
    assert call(ID + "/auth/register", "POST", {"email": email, "password": pw, "full_name": "Test"})[0] == 201
    if kyc != "none":
        subprocess.run([sys.executable, "manage.py", "set_kyc", "--email", email, "--status", kyc],
                       cwd=ROOT / "services" / "identity", check=True, capture_output=True, env=os.environ.copy())
    s, b = call(ID + "/auth/login", "POST", {"email": email, "password": pw})
    return (b["access_token"], email) if with_email else b["access_token"]


def money(n):
    return {"amount_minor": n, "currency": "KZT"}


def key():
    return "k-" + uuid.uuid4().hex


def balance(acc, tok):
    b = call(BK + f"/accounts/{acc}", token=tok)[1]
    return b["balance"]["amount_minor"], b.get("available", {}).get("amount_minor")


alice = new_client()
bob, bob_email = new_client(with_email=True)
carl, carl_email = new_client(kyc="none", with_email=True)
dan, dan_email = new_client(with_email=True)  # одобрен, но счёта нет
a = call(BK + "/accounts", "POST", {"currency": "KZT"}, alice)[1]["id"]
b = call(BK + "/accounts", "POST", {"currency": "KZT"}, bob)[1]["id"]
call(BK + "/accounts", "POST", {"currency": "KZT"}, carl)
call(BK + f"/accounts/{a}/topup", "POST", {"amount": money(500_000_00)}, alice, key())
T = BK + "/transfers"
body = lambda **kw: {"from_account_id": a, "amount": money(10_000_00), **kw}
bal = lambda acc, tok: call(BK + f"/accounts/{acc}", token=tok)[1]["balance"]["amount_minor"]

s, r = call(T, "POST", body(to_email=bob_email), alice, key())
check("перевод по email: 201 completed", s == 201 and r["status"] == "completed", (s, r))
check("деньги ушли: alice -10 000, bob +10 000", bal(a, alice) == 490_000_00 and bal(b, bob) == 10_000_00, (bal(a, alice), bal(b, bob)))
s, r = call(T, "POST", body(to_email=bob_email.upper()), alice, key())
check("регистр email не важен", s == 201, (s, r))
k = key()
s, r1 = call(T, "POST", body(to_email=bob_email), alice, k)
s2, r2 = call(T, "POST", body(to_email=bob_email), alice, k)
check("повтор с тем же ключом: тот же перевод", s == s2 == 201 and r1["id"] == r2["id"], (r1, r2))

unknown = call(T, "POST", body(to_email="nobody-%s@example.com" % uuid.uuid4().hex[:6]), alice, key())
nokyc = call(T, "POST", body(to_email=carl_email), alice, key())
noacc = call(T, "POST", body(to_email=dan_email), alice, key())
check("нет такого клиента: 404", unknown[0] == 404, unknown)
check("клиент без KYC: 404", nokyc[0] == 404, nokyc)
check("нет счёта в этой валюте: 404", noacc[0] == 404, noacc)
check("все три отказа выглядят одинаково (не раскрываем, кто есть в банке)",
      unknown[1]["code"] == nokyc[1]["code"] == noacc[1]["code"] and unknown[1].get("detail") == nokyc[1].get("detail") == noacc[1].get("detail"),
      (unknown[1], nokyc[1], noacc[1]))
s, r = call(T, "POST", body(to_email="not-an-email"), alice, key())
check("не email: 422", s == 422, (s, r))
s, r = call(T, "POST", body(to_email=bob_email, to_account_id=b), alice, key())
check("email и счёт вместе: 422", s == 422, (s, r))
s, r = call(T, "POST", body(), alice, key())
check("ничего не указано: 422", s == 422, (s, r))
alice_email = call(ID + "/auth/me", token=alice)[1].get("email")
if alice_email:
    s, r = call(T, "POST", body(to_email=alice_email), alice, key())
    check("перевод себе по email: 422", s == 422, (s, r))
s, r = call(T, "POST", body(to_email=bob_email), None, key())
check("без токена: 401", s == 401, s)
s, r = call(T, "POST", {**body(to_email=bob_email), "amount": money(2_000_000_00)}, alice, key())
check("крупный по email тоже проходит антифрод (не 201)", s in (202, 422), (s, r))

print(f"\n{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
