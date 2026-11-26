"""Демо-часы на живых сервисах (сначала: python scripts/dev.py).

    python scripts/smoke_clock.py
"""
import json
import os
import random
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ID, BK = "http://127.0.0.1:8002/api/v1", "http://127.0.0.1:8001/api/v1"
results = []


def call(url, method="GET", body=None, token=None):
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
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


def register_login(prefix):
    email, pw = f"{prefix}{uuid.uuid4().hex[:8]}@example.com", "correct-horse-battery"
    s, _ = call(ID + "/auth/register", "POST", {"email": email, "password": pw, "full_name": "Test"})
    assert s == 201, s
    return email, pw


def login(email, pw):
    s, b = call(ID + "/auth/login", "POST", {"email": email, "password": pw})
    assert s == 200, (s, b)
    return b["access_token"]


def me(token):
    return call(ID + "/auth/me", token=token)[1]["kyc_status"]


def new_iin():
    return "".join(random.choice("0123456789") for _ in range(12))


# оператор
op_email = f"op{uuid.uuid4().hex[:6]}@example.com"
subprocess.run([sys.executable, "manage.py", "create_staff", "--email", op_email, "--role", "operator"], cwd=ROOT / "services" / "identity",
               check=True, capture_output=True, env={**os.environ, "STAFF_PASSWORD": "operator-password-1"})
op = login(op_email, "operator-password-1")
c_email, c_pw = register_login("clk")
cl = login(c_email, c_pw)

C = BK + "/demo/clock"
s, b = call(C)
check("без токена: 401", s == 401, (s, b))
s, b = call(C, token=cl)
check("клиент читает часы: 200", s == 200, (s, b))
call(C + "/reset", "POST", {}, op)
s, b = call(C, token=op)
check("после сброса сдвиг 0", s == 200 and b["offset_days"] == 0, b)
s, b = call(C + "/advance", "POST", {"days": 30}, cl)
check("клиент не может перематывать: 403", s == 403, (s, b))
s, b = call(C + "/advance", "POST", {"days": 30}, op)
check("оператор +30 дней", s == 200 and b["offset_days"] == 30, (s, b))
s, b = call(C, token=cl)
check("GET показывает +30 дней", s == 200 and b["offset_days"] == 30 and b["now"] > b["real_now"], b)
for bad in (0, -1, 400, "5", 1.5, None, True):
    s, b = call(C + "/advance", "POST", {"days": bad}, op)
    check(f"days={bad!r}: 422", s == 422, (s, b))
s, b = call(C + "/reset", "POST", {}, cl)
check("клиент не может сбросить: 403", s == 403, (s, b))
s, b = call(C + "/reset", "POST", {}, op)
check("сброс: сдвиг 0", s == 200 and b["offset_days"] == 0, b)

print(f"\n{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
