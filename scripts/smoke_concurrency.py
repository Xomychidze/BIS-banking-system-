"""B2: concurrency smoke tests. Local dev services only; creates test data.
Run: python scripts/smoke_concurrency.py
"""
import json
import os
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

ROOT = Path(__file__).resolve().parent.parent
ID = "http://127.0.0.1:8002/api/v1"
BANK = "http://127.0.0.1:8001/api/v1"


def key():
    return "k-" + uuid.uuid4().hex


def money(n):
    return {"amount_minor": n, "currency": "KZT"}


# HTTP хүсэлт илгээж, алдааны хариуг ч хадгална.
def call(url, method="GET", body=None, token=None, idem=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if idem:
        headers["Idempotency-Key"] = idem
    req = urllib.request.Request(
        url, method=method, headers=headers,
        data=json.dumps(body).encode() if body is not None else None,
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    except (OSError, TimeoutError) as error:
        return 0, {"error": str(error)}
    try:
        return status, json.loads(raw) if raw else {}
    except ValueError:
        return status, {"raw": raw[:300].decode(errors="replace")}


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def expect(response, expected, label):
    status, data = response
    require(status == expected, f"{label}: expected={expected} actual={status} body={data}")
    return data


def manage(*args, extra_env=None):
    subprocess.run(
        [sys.executable, "manage.py", *args],
        cwd=ROOT / "services" / "identity",
        env={**os.environ, **(extra_env or {})},
        check=True, capture_output=True, text=True,
    )


def login(email, password):
    return expect(call(ID + "/auth/login", "POST", {
        "email": email, "password": password,
    }), 200, "Login")["access_token"]


# Тест бүрд шинэ хэрэглэгч болон данс үүсгэнэ.
def new_client():
    email = f"concurrency-{uuid.uuid4().hex}@example.com"
    password = "correct-horse-battery"
    expect(call(ID + "/auth/register", "POST", {
        "email": email, "password": password, "full_name": "Concurrency Test",
    }), 201, "Register")
    manage("set_kyc", "--email", email, "--status", "approved")
    return login(email, password)


def new_operator():
    email = f"concurrency-op-{uuid.uuid4().hex}@example.com"
    password = "operator-password-1"
    manage("create_staff", "--email", email, "--role", "operator",
           extra_env={"STAFF_PASSWORD": password})
    return login(email, password)


def account(token):
    return expect(call(BANK + "/accounts", "POST", {"currency": "KZT"}, token),
                  201, "Open account")["id"]


def topup(acc, token, amount):
    expect(call(BANK + f"/accounts/{acc}/topup", "POST",
                {"amount": money(amount)}, token, key()), 201, "Topup")


def balances(acc, token):
    data = expect(
        call(BANK + f"/accounts/{acc}", token=token),
        200,
        "Account balance",
    )

    # Дансны нийт үлдэгдэл
    balance = data["balance"]["amount_minor"]

    # Түр хугацаанд түгжигдсэн мөнгө
    hold = data["hold"]["amount_minor"]

    # Ашиглах боломжтой үлдэгдэл
    available = balance - hold

    return balance, available

def transfer(a, b, token, amount, idem):
    return call(BANK + "/transfers", "POST", {
        "from_account_id": a, "to_account_id": b, "amount": money(amount),
    }, token, idem)


def pair(funding):
    alice, bob = new_client(), new_client()
    a, b = account(alice), account(bob)
    topup(a, alice, funding)
    return alice, bob, a, b


# Barrier: бүх thread бэлэн болсны дараа зэрэг эхэлнэ.
def parallel(n, task):
    gate = Barrier(n)

    def worker(i):
        gate.wait(timeout=30)
        return task(i)

    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=n) as pool:
        futures = [pool.submit(worker, i) for i in range(n)]
        responses = [f.result() for f in futures]
    print(f"  Requests={n}, statuses={dict(sorted(Counter(s for s, _ in responses).items()))}, "
          f"elapsed={time.monotonic() - start:.2f}s")
    return responses


def test_50_transfers():
    # 50 хүсэлтэд хүрэлцэхгүй үлдэгдэл: overdraft-ийг шалгана.
    amount = 10_000_00
    alice, bob, a, b = pair(26 * amount)
    # Танил хүлээн авагч болгохын тулд эхний энгийн гүйлгээ.
    expect(transfer(a, b, alice, amount, key()), 201, "Warm-up transfer")
    before_a, before_available = balances(a, alice)
    before_b, _ = balances(b, bob)
    require(before_a == before_available == 25 * amount, "Invalid starting balance")
    keys = [key() for _ in range(50)]
    responses = parallel(50, lambda i: transfer(a, b, alice, amount, keys[i]))
    completed, flagged, denied, errors = [], [], [], []
    for status, data in responses:
        if status == 201 and data.get("status") == "completed":
            completed.append(data["id"])
        elif status == 202 and data.get("status") == "flagged":
            flagged.append(data["id"])
        elif status == 422 and data.get("code") in {"insufficient_funds", "fraud_denied"}:
            denied.append(data.get("code"))
        else:
            errors.append((status, data))
    after_a, available_a = balances(a, alice)
    after_b, available_b = balances(b, bob)
    print(f"  completed={len(completed)} flagged={len(flagged)} denied={dict(Counter(denied))}")
    print(f"  Sender: {before_a} -> {after_a}; available={available_a}; receiver: {before_b} -> {after_b}")
    require(not errors, f"Unexpected responses: {errors}")
    require(len(completed) > 0, "No concurrent transfer completed; scenario did not exercise successful debits")
    require(len(completed) == len(set(completed)) and len(flagged) == len(set(flagged)), "Duplicate IDs")
    require(after_a == before_a - len(completed) * amount, "Sender balance mismatch")
    require(after_b == before_b + len(completed) * amount, "Receiver balance mismatch")
    require(available_a == after_a - len(flagged) * amount, "Fraud hold mismatch")
    require(after_a >= 0 and available_a >= 0 and available_b >= 0, "Negative balance")
    require(after_a + after_b == before_a + before_b, "Money conservation violated")
    require(len(completed) + len(flagged) <= 25, "Overdraft accepted")
    require(len(denied) >= 25, "Overspending not rejected")


def test_idempotency():
    amount = 10_000_00
    alice, bob, a, b = pair(100_000_00)
    before_a, _ = balances(a, alice)
    before_b, _ = balances(b, bob)
    shared_key = key()
    responses = parallel(2, lambda _: transfer(a, b, alice, amount, shared_key))
    first = expect(responses[0], 201, "First idempotent response")
    second = expect(responses[1], 201, "Second idempotent response")
    require(first["id"] == second["id"], "Two transfers created for one key")
    require(first["status"] == second["status"] == "completed", "Unexpected transfer state")
    require(balances(a, alice) == (before_a - amount, before_a - amount), "Sender debited more/less than once")
    require(balances(b, bob) == (before_b + amount, before_b + amount), "Receiver credited more/less than once")


def test_six_deposits():
    token = new_client()
    acc = account(token)
    amount = 100_000_00
    topup(acc, token, 1_000_000_00)
    before, _ = balances(acc, token)
    keys = [key() for _ in range(6)]
    responses = parallel(6, lambda i: call(BANK + "/deposits", "POST", {
        "account_id": acc, "amount": money(amount), "term_days": 30,
    }, token, keys[i]))
    opened = [d for s, d in responses if s == 201]
    failed = [(s, d) for s, d in responses if s != 201]
    print(f"  Opened={len(opened)}, rejected={failed}")
    require(len(opened) == 5 and len(failed) == 1, f"Expected five deposits, got {responses}")
    require(failed[0][0] == 422 and failed[0][1].get("code") == "limit_exceeded", f"Wrong limit response: {failed}")
    data = expect(call(BANK + "/deposits", token=token), 200, "List deposits")
    active = [d for d in data["items"] if d["status"] == "active"]
    require(len(active) == 5 and len({d["id"] for d in opened}) == 5, "Active deposit limit violated")
    require({d["id"] for d in active} == {d["id"] for d in opened}, "Stored deposits do not match responses")
    require(balances(acc, token) == (before - 5 * amount, before - 5 * amount), "Deposit debit mismatch")


def test_fraud_decision():
    alice, bob, a, b = pair(9_000_000_00)
    operators = [new_operator(), new_operator()]
    expect(transfer(a, b, alice, 10_000_00, key()), 201, "Warm-up transfer")
    before_a, _ = balances(a, alice)
    before_b, _ = balances(b, bob)
    amount = 1_500_000_00
    case = expect(transfer(a, b, alice, amount, key()), 202, "Create fraud case")
    require(case["status"] == "flagged", "Case not flagged")
    require(balances(a, alice) == (before_a, before_a - amount), "Incorrect initial hold")
    case_id = case["id"]
    actions = ["release", "reject"]
    responses = parallel(2, lambda i: call(
        BANK + f"/backoffice/fraud/cases/{case_id}/{actions[i]}",
        "POST", {"note": "Concurrency test"}, operators[i],
    ))
    require(sorted(s for s, _ in responses) == [200, 409], f"Expected one 200 and one 409: {responses}")
    winner = next(i for i, (s, _) in enumerate(responses) if s == 200)
    data = responses[winner][1]
    released = actions[winner] == "release"
    require(data["id"] == case_id and data["status"] == ("released" if released else "rejected"), "Incorrect final fraud status")
    require(bool(data.get("transfer_id")) == released, "Unexpected transfer_id")
    debit = amount if released else 0
    require(balances(a, alice) == (before_a - debit, before_a - debit), "Sender balance or hold mismatch")
    require(balances(b, bob) == (before_b + debit, before_b + debit), "Receiver balance mismatch")
    print(f"  Winning decision={actions[winner]}, competing decision=409")


def main():
    tests = [
        ("B2.1 50 concurrent transfers", test_50_transfers),
        ("B2.2 identical Idempotency-Key", test_idempotency),
        ("B2.3 six concurrent deposits", test_six_deposits),
        ("B2.4 simultaneous fraud decisions", test_fraud_decision),
    ]
    passed = 0
    for name, test in tests:
        print(f"\n{name}", flush=True)
        try:
            test()
        except Exception as error:
            print(f"FAIL {name}: {error}", flush=True)
            traceback.print_exc()
        else:
            passed += 1
            print(f"PASS {name}", flush=True)
    print(f"\n{'=' * 60}\nPASS: {passed}\nFAIL: {len(tests) - passed}\nTOTAL: {passed}/{len(tests)}\n{'=' * 60}")
    return 0 if passed == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
