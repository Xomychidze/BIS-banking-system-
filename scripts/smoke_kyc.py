"""Проверка потока KYC на живых сервисах (сначала: python scripts/dev.py).

    python scripts/smoke_kyc.py

Клиент подаёт заявку -> она в очереди оператора -> решение -> статус клиента меняется -> деньги/карты открываются.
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


APP = lambda iin: {"full_name": "Иван Тестов", "iin": iin, "birth_date": "1995-05-20", "document_number": "n1234567"}

# оператор
op_email = f"op{uuid.uuid4().hex[:6]}@example.com"
subprocess.run([sys.executable, "manage.py", "create_staff", "--email", op_email, "--role", "operator"], cwd=ROOT / "services" / "identity",
               check=True, capture_output=True, env={**os.environ, "STAFF_PASSWORD": "operator-password-1"})
op = login(op_email, "operator-password-1")

a_email, a_pw = register_login("kycA")
b_email, b_pw = register_login("kycB")
a, b = login(a_email, a_pw), login(b_email, b_pw)

check("новый клиент: kyc none", me(a) == "none")
s, r = call(BK + "/accounts", "POST", {"currency": "KZT"}, a)
check("без KYC счёт не открыть (403 kyc_required)", s == 403 and r.get("code") == "kyc_required", (s, r))

iin = new_iin()
check("без токена заявку не подать (401)", call(ID + "/kyc/applications", "POST", APP(iin))[0] == 401)
check("оператор не подаёт заявки (403)", call(ID + "/kyc/applications", "POST", APP(iin), op)[0] == 403)
for bad, name in [({**APP(iin), "iin": "123"}, "короткий ИИН"), ({**APP(iin), "birth_date": "2015-01-01"}, "младше 18"),
                  ({**APP(iin), "document_number": "!!"}, "плохой документ"), ({"full_name": "X"}, "пустая заявка")]:
    s, r = call(ID + "/kyc/applications", "POST", bad, a)
    check(f"валидация: {name} (422)", s == 422 and r.get("code") == "validation_error", (s, r))

s, app = call(ID + "/kyc/applications", "POST", APP(iin), a)
check("заявка подана (201, pending)", s == 201 and app["status"] == "pending", (s, app))
check("статус клиента стал pending", me(a) == "pending")
check("повторная заявка нельзя (409)", call(ID + "/kyc/applications", "POST", APP(new_iin()), a)[0] == 409)
s, r = call(ID + "/kyc/applications", "POST", APP(iin), b)
check("чужой ИИН уже занят (422)", s == 422 and r["errors"][0]["field"] == "iin", (s, r))
s, r = call(ID + "/kyc/applications/mine", token=a)
check("клиент видит свою заявку", s == 200 and r["item"]["id"] == app["id"])

check("клиент не видит очередь (403)", call(ID + "/kyc/applications", token=a)[0] == 403)
check("очередь без токена (401)", call(ID + "/kyc/applications")[0] == 401)
s, q = call(ID + "/kyc/applications?status=pending", token=op)
check("оператор видит заявку в очереди", s == 200 and any(i["id"] == app["id"] for i in q["items"]))
check("плохой фильтр (422)", call(ID + "/kyc/applications?status=zzz", token=op)[0] == 422)

dec = f"{ID}/kyc/applications/{app['id']}/decision"
check("клиент не решает (403)", call(dec, "POST", {"decision": "approved"}, a)[0] == 403)
s, r = call(dec, "POST", {"decision": "rejected"}, op)
check("отказ без причины (422)", s == 422, (s, r))
s, r = call(dec, "POST", {"decision": "rejected", "reason": "Фото документа нечитаемо"}, op)
check("отказ с причиной (200)", s == 200 and r["status"] == "rejected", (s, r))
check("статус клиента rejected", me(a) == "rejected")
check("повторное решение (409)", call(dec, "POST", {"decision": "approved"}, op)[0] == 409)
check("клиент видит причину отказа", call(ID + "/kyc/applications/mine", token=a)[1]["item"]["reason"].startswith("Фото"))

s, app2 = call(ID + "/kyc/applications", "POST", APP(iin), a)
check("после отказа можно подать заново (тот же ИИН)", s == 201, (s, app2))
s, r = call(f"{ID}/kyc/applications/{app2['id']}/decision", "POST", {"decision": "approved"}, op)
check("одобрение (200)", s == 200 and r["status"] == "approved", (s, r))
check("статус клиента approved", me(a) == "approved")
check("одобренному повторно подать нельзя (409)", call(ID + "/kyc/applications", "POST", APP(new_iin()), a)[0] == 409)

# bank кэширует KYC на 60 с: отрицательный ответ мог закэшироваться
s, r = call(BK + "/accounts", "POST", {"currency": "KZT"}, a)
check("после одобрения счёт открывается сразу (201)", s == 201, (s, r))
print(f"\nИТОГ: {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
