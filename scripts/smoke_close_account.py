"""Smoke: оператор закрывает счёт клиента (POST /backoffice/accounts/{id}/close).

Запуск (bank и identity уже работают): python scripts/smoke_close_account.py
Порты можно переопределить: ID_URL=http://127.0.0.1:8003/api/v1 BANK_URL=http://127.0.0.1:8001/api/v1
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
ID = os.environ.get("ID_URL", "http://127.0.0.1:8002/api/v1")
BK = os.environ.get("BANK_URL", "http://127.0.0.1:8001/api/v1")
results = []


def call(url, method="GET", body=None, token=None, idem=False):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if idem:
        headers["Idempotency-Key"] = str(uuid.uuid4())
    req = urllib.request.Request(url, method=method, headers=headers,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name, "" if ok else extra)


def login(email, pw):
    s, b = call(ID + "/auth/login", "POST", {"email": email, "password": pw})
    assert s == 200, (s, b)
    return b["access_token"]


def staff(role):
    email, pw = f"{role}-{uuid.uuid4().hex[:8]}@example.com", "staff-password-123"
    subprocess.run([sys.executable, "manage.py", "create_staff", "--email", email, "--role", role],
                   cwd=ROOT / "services" / "identity", check=True, capture_output=True,
                   env={**os.environ, "STAFF_PASSWORD": pw})
    return login(email, pw)


def approved_client(op):
    email, pw = f"close-{uuid.uuid4().hex[:8]}@example.com", "correct-horse-battery"
    s, _ = call(ID + "/auth/register", "POST", {"email": email, "password": pw, "full_name": "Close Test"})
    assert s == 201, s
    tok = login(email, pw)
    iin = "".join(random.choice("0123456789") for _ in range(12))
    s, app = call(ID + "/kyc/applications", "POST", {"full_name": "Иван Тестов", "iin": iin, "birth_date": "1995-05-20",
                                                     "document_number": "n1234567"}, tok)
    assert s == 201, (s, app)
    s, _ = call(ID + f"/kyc/applications/{app['id']}/decision", "POST", {"decision": "approved", "reason": ""}, op)
    assert s == 200, s
    return tok


def main():
    op = staff("operator")
    client = approved_client(op)
    s, acc = call(BK + "/accounts", "POST", {"currency": "KZT"}, client)
    assert s == 201, (s, acc)
    close = BK + f"/backoffice/accounts/{acc['id']}/close"

    check("без токена 401", call(close, "POST", {})[0] == 401)
    check("клиент 403", call(close, "POST", {}, client)[0] == 403)
    check("чужой/несуществующий счёт 404", call(BK + f"/backoffice/accounts/{uuid.uuid4()}/close", "POST", {}, op)[0] == 404)

    s, _ = call(BK + f"/accounts/{acc['id']}/topup", "POST", {"amount": {"amount_minor": 500_000, "currency": "KZT"}}, client, idem=True)
    assert s == 201, s
    s, b = call(close, "POST", {"reason": "тест"}, op)
    check("счёт с деньгами: 409 account_not_empty", s == 409 and b.get("code") == "account_not_empty", (s, b))

    # выводим деньги вкладом, тогда держит уже вклад
    s, dep = call(BK + "/deposits", "POST", {"account_id": acc["id"], "amount": {"amount_minor": 500_000, "currency": "KZT"},
                                            "term_days": 30}, client, idem=True)
    assert s == 201, (s, dep)
    s, b = call(close, "POST", {}, op)
    check("активный вклад: 409 account_not_empty", s == 409 and b.get("code") == "account_not_empty", (s, b))

    s, _ = call(BK + f"/deposits/{dep['id']}/close", "POST", {}, client, idem=True)
    assert s == 200, s
    # досрочно деньги вернулись на счёт: переводим их на второй счёт клиента, чтобы обнулить
    s, acc2 = call(BK + "/accounts", "POST", {"currency": "KZT"}, client)
    assert s == 201, s
    s, t = call(BK + "/transfers", "POST", {"from_account_id": acc["id"], "to_account_id": acc2["id"],
                                           "amount": {"amount_minor": 500_000, "currency": "KZT"}}, client, idem=True)
    assert s == 201, (s, t)

    s, b = call(close, "POST", {"reason": "по заявлению клиента"}, op)
    check("пустой счёт закрывается: 200, status closed", s == 200 and b.get("status") == "closed", (s, b))
    check("повторное закрытие: 409 conflict", call(close, "POST", {}, op)[0] == 409)

    s, lst = call(BK + "/accounts", "GET", token=client)
    check("клиент больше не видит закрытый счёт", s == 200 and acc["id"] not in [a["id"] for a in lst["items"]])
    s, st = call(BK + f"/accounts/{acc['id']}/statement", "GET", token=client)
    check("выписка закрытого счёта сохранилась", s == 200 and len(st["items"]) >= 4, (s, st))
    s, b = call(BK + f"/accounts/{acc['id']}/topup", "POST", {"amount": {"amount_minor": 100, "currency": "KZT"}}, client, idem=True)
    check("по закрытому счёту операции запрещены", s == 422 and b.get("code") == "account_frozen", (s, b))

    print(f"\nTOTAL: {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
