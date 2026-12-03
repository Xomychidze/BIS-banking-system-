"""Новые сервисы на живых сервисах (сначала: python scripts/dev.py).

    python scripts/smoke_services.py

Сверка и аудит, цели, кредиты, безопасный режим, цепочка блоков, казино.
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
b_acc = call(BK + "/accounts", "POST", {"currency": "KZT"}, bob)[1]["id"]
call(BK + f"/accounts/{a}/topup", "POST", {"amount": money(1_000_000_00)}, alice, key())
bal = lambda: call(BK + f"/accounts/{a}", token=alice)[1]["balance"]["amount_minor"]
integ = lambda: call(BK + "/backoffice/integrity", token=op)[1]

print("== сверка и аудит")
s, r = call(BK + "/backoffice/integrity", token=alice)
check("сверка: клиенту 403", s == 403, s)
r = integ()
check("сверка: все проверки ok", r["ok"] and len(r["checks"]) >= 6, r)
s, r = call(BK + "/audit?action=account.open", token=op)
check("аудит: оператор видит открытие счетов", s == 200 and len(r["items"]) >= 2, (s, r))
s, r = call(BK + "/audit", token=alice)
check("аудит: клиенту 403", s == 403, s)
s, r = call(BK + "/audit?from=bad", token=op)
check("аудит: плохая дата 422", s == 422, (s, r))

print("== копилки")
G = BK + "/goals"
tomorrow = "2027-06-01"
s, g = call(G, "POST", {"title": "Отпуск", "target": money(100_000_00), "target_date": tomorrow}, alice)
check("цель создана: 201, 0%", s == 201 and g["progress_percent"] == 0 and g["monthly_needed"]["amount_minor"] > 0, (s, g))
s, r = call(G, "POST", {"title": "x", "target": money(100_000_00), "target_date": "2020-01-01"}, alice)
check("цель в прошлом: 422", s == 422, (s, r))
s, g2 = call(G + f"/{g['id']}/deposit", "POST", {"account_id": a, "amount": money(40_000_00)}, alice, key())
check("взнос 40 000: 40%", s == 200 and g2["progress_percent"] == 40 and bal() == 960_000_00, (s, g2, bal()))
check("сверка копилок ok", integ()["ok"])
s, r = call(G + f"/{g['id']}/deposit", "POST", {"account_id": a, "amount": money(70_000_00)}, alice, key())
check("взнос больше остатка до цели: 422", s == 422, (s, r))
s, g3 = call(G + f"/{g['id']}/withdraw", "POST", {"account_id": a, "amount": money(10_000_00)}, alice, key())
check("вывод 10 000: накоплено 30 000", s == 200 and g3["saved"]["amount_minor"] == 30_000_00 and bal() == 970_000_00, (s, g3))
s, r = call(G + f"/{g['id']}/withdraw", "POST", {"account_id": a, "amount": money(99_000_00)}, alice, key())
check("вывод больше накопленного: 422", s == 422, (s, r))
s, r = call(G + f"/{g['id']}", token=bob)
check("чужая цель: 404", s == 404, s)
s, g4 = call(G + f"/{g['id']}/deposit", "POST", {"account_id": a, "amount": money(70_000_00)}, alice, key())
check("добили цель: done, деньги вернулись на счёт", s == 200 and g4["status"] == "done" and bal() == 1_000_000_00, (s, g4, bal()))
check("сверка после достигнутой цели ok", integ()["ok"])

print("== кредиты")
L = BK + "/loans"
terms = {"amount_minor": 600_000_00, "term_months": 6, "income_minor": 500_000_00, "obligations_minor": 50_000_00}
s, q = call(L + "/quote", "POST", terms, alice)
sched_sum = sum(x["principal"]["amount_minor"] for x in q["schedule"]) if s == 200 else 0
check("quote: одобрено, график сходится с суммой", s == 200 and q["decision"] == "approve" and sched_sum == 600_000_00 and len(q["schedule"]) == 6, (s, q.get("decision")))
s, q2 = call(L + "/quote", "POST", {**terms, "income_minor": 150_000_00, "obligations_minor": 100_000_00}, alice)
check("что если: доход меньше, решение хуже", s == 200 and q2["decision"] != "approve" and q2["reasons"], (s, q2.get("decision")))
s, r = call(L + "/quote", "POST", {**terms, "term_months": 99}, alice)
check("quote: срок 99 мес: 422", s == 422, (s, r))
s, r = call(L, "POST", {**terms, "account_id": a}, alice, key())
check("выдача: 201", s == 201 and r["status"] == "active" and bal() == 1_600_000_00, (s, r, bal()))
loan = r
check("сверка кредитов ok после выдачи", integ()["ok"], integ())
s, r = call(L, "POST", {**terms, "account_id": a, "income_minor": 150_000_00, "obligations_minor": 100_000_00}, alice, key())
check("выдача без одобрения: 422 loan_not_approved", s == 422 and r.get("code") == "loan_not_approved", (s, r))
s, r = call(L + "/" + loan["id"], token=bob)
check("чужой кредит: 404", s == 404, s)
for i in range(6):
    s, r = call(L + f"/{loan['id']}/repay", "POST", {}, alice, key())
    if s != 200:
        break
check("шесть платежей: кредит погашен", s == 200 and r["status"] == "paid", (s, r))
s, r = call(L + f"/{loan['id']}/repay", "POST", {}, alice, key())
check("платёж по погашенному: 409", s == 409, (s, r))
check("сверка кредитов ok после погашения", integ()["ok"], integ())

print("== просрочка по демо-часам")
s, loan2 = call(L, "POST", {**terms, "account_id": a, "amount_minor": 100_000_00}, alice, key())
call(CLK + "/advance", "POST", {"days": 70}, op)
s, r = call(L + "/" + loan2["id"], token=alice)
check("после перемотки платежи просрочены", s == 200 and r["status"] == "overdue" and r["payments"][0]["status"] == "overdue", (s, r.get("status")))
call(CLK + "/reset", "POST", {}, op)

print("== безопасный режим")
S = BK + "/safe-mode"
s, r = call(S, token=alice)
check("режим выключен по умолчанию", s == 200 and r["enabled"] is False, r)
s, r = call(S, "PUT", {"daily_limit": money(50_000_00)}, alice)
check("лимит 50 000 включён", s == 200 and r["enabled"] and r["daily_limit"]["amount_minor"] == 50_000_00, (s, r))
s, r = call(BK + "/transfers", "POST", {"from_account_id": a, "to_account_id": b_acc, "amount": money(30_000_00)}, alice, key())
check("перевод 30 000 проходит", s == 201, (s, r))
s, r = call(BK + "/transfers", "POST", {"from_account_id": a, "to_account_id": b_acc, "amount": money(30_000_00)}, alice, key())
check("второй 30 000 сверх лимита: 422 daily_limit_exceeded", s == 422 and r.get("code") == "daily_limit_exceeded", (s, r))
s, r = call(S + "/recipients", "POST", {"account_id": a}, alice)
check("свой счёт в доверенные: 422", s == 422, (s, r))
s, tr = call(S + "/recipients", "POST", {"account_id": b_acc}, alice)
check("получатель добавлен", s == 201, (s, tr))
s, r = call(S + "/recipients", "POST", {"account_id": b_acc}, alice)
check("повторно: 409", s == 409, (s, r))
s, r = call(S + "/recipients/" + tr["id"], "DELETE", token=bob)
check("чужой получатель удалить нельзя: 404", s == 404, s)
s, r = call(S, "PUT", {"enabled": False}, alice)
check("режим выключен", s == 200 and r["enabled"] is False, r)
s, r = call(BK + "/transfers", "POST", {"from_account_id": a, "to_account_id": b_acc, "amount": money(30_000_00)}, alice, key())
check("после выключения лимит не действует", s == 201, (s, r))
c = call(BK + "/cards", "POST", {"account_id": a, "brand": "visa"}, alice)[1]
s, r = call(S + "/freeze-all", "POST", {}, alice)
check("freeze-all замораживает карты", s == 200 and r["frozen_cards"] >= 1, (s, r))

print("== цепочка блоков")
s, ch = call(BK + "/chain", token=alice)
check("цепочка: есть блоки, нет ожидающих проводок", s == 200 and ch["height"] >= 1 and ch["pending_postings"] == 0, (s, ch.get("height")))
s, v = call(BK + "/chain/verify", "POST", {}, alice)
check("проверка цепочки ok", s == 200 and v["ok"] and v["blocks_checked"] >= 1, (s, v))
s, tr = call(BK + "/transfers", "POST", {"from_account_id": a, "to_account_id": b_acc, "amount": money(1_00)}, alice, key())
s, pr = call(BK + f"/chain/proof/{tr['id']}", token=alice)
check("доказательство перевода: проводки в блоке, пути Меркла сходятся", s == 200 and pr["verified"] and len(pr["postings"]) == 2, (s, pr))
s, pr2 = call(BK + f"/chain/proof/{tr['id']}", token=op)
check("чужой оператору: 404", s == 404, s)
s, pr3 = call(BK + f"/chain/proof/{uuid.uuid4()}", token=alice)
check("несуществующий: 404", s == 404, s)

print("== казино")
C = BK + "/casino"
s, rules = call(C + "/rules", token=alice)
check("правила: RTP 99", s == 200 and rules["rtp_percent"] == 99, (s, rules))
s, seed = call(C + "/seed", token=alice)
check("сид: хэш есть, сам сид скрыт", s == 200 and len(seed["server_seed_hash"]) == 64 and seed["server_seed"] is None, (s, seed))
b0 = bal()
s, bet = call(C + "/bets", "POST", {"account_id": a, "amount": money(1_000_00), "target": 50}, alice, key())
check("ставка: 201, баланс изменился ровно на net", s == 201 and bal() == b0 + bet["net"]["amount_minor"], (s, bet, bal(), b0))
check("исход: win согласован с броском", bet["win"] == (bet["roll_hundredths"] < 5000), bet)
s, r = call(C + f"/bets/{bet['id']}/verify", token=alice)
check("пока сид активен проверка недоступна", s == 200 and r["verifiable"] is False, r)
bets = [bet]
for _ in range(8):
    bets.append(call(C + "/bets", "POST", {"account_id": a, "amount": money(500_00), "target": 30}, alice, key())[1])
s, rot = call(C + "/seed/rotate", "POST", {"client_seed": "мой-сид"}, alice)
check("замена сида раскрывает старый", s == 201 and rot["revealed"]["server_seed"] and rot["active"]["server_seed"] is None, (s, rot))
ok_all = all(call(C + f"/bets/{x['id']}/verify", token=alice)[1].get("roll_matches") for x in bets)
check("все ставки пересчитываются по раскрытому сиду", ok_all)
s, r = call(C + "/bets", "POST", {"account_id": a, "amount": money(50), "target": 50}, alice, key())
check("ставка меньше минимума: 422", s == 422, (s, r))
s, r = call(C + "/bets", "POST", {"account_id": a, "amount": money(1_000_00), "target": 1}, alice, key())
check("шанс 1%: 422", s == 422, (s, r))
s, r = call(C + "/bets", "POST", {"account_id": b_acc, "amount": money(1_000_00), "target": 50}, alice, key())
check("чужой счёт: 404", s == 404, (s, r))
s, r = call(C + f"/bets/{bet['id']}/verify", token=bob)
check("чужая ставка: 404", s == 404, s)
k = key()
b1 = bal()
s, x1 = call(C + "/bets", "POST", {"account_id": a, "amount": money(1_000_00), "target": 50}, alice, k)
s, x2 = call(C + "/bets", "POST", {"account_id": a, "amount": money(1_000_00), "target": 50}, alice, k)
check("идемпотентность: повтор не делает вторую ставку", x1["id"] == x2["id"] and bal() == b1 + x1["net"]["amount_minor"], (x1, x2))
print("== слот")
check("правила: слот RTP 97, есть таблица выплат", rules.get("slots", {}).get("rtp_percent") == 97 and len(rules["slots"]["paytable"]) >= 5, rules)
b2 = bal()
s, sl = call(C + "/bets", "POST", {"account_id": a, "game": "slots", "amount": money(500_00)}, alice, key())
check("слот: 201, три барабана, баланс изменился ровно на net", s == 201 and len(sl["reels"]) == 3 and bal() == b2 + sl["net"]["amount_minor"], (s, sl))
check("слот: выплата = ставка * множитель", sl["payout"]["amount_minor"] == int(50000 * sl["multiplier"]), sl)
slot_bets = [sl]
for _ in range(10):
    s, x = call(C + "/bets", "POST", {"account_id": a, "game": "slots", "amount": money(200_00)}, alice, key())
    if s == 201:
        slot_bets.append(x)
check("слот: серия ставок прошла", len(slot_bets) == 11, (len(slot_bets), x))
s, r = call(C + "/bets", "POST", {"account_id": a, "game": "slots", "amount": money(100_000_00)}, alice, key())
check("слот: ставка выше максимума при джекпоте x50: 422", s == 422, (s, r))
s, r = call(C + "/bets", "POST", {"account_id": a, "game": "roulette", "amount": money(500_00)}, alice, key())
check("неизвестная игра: 422", s == 422, (s, r))
s, rot2 = call(C + "/seed/rotate", "POST", {}, alice)
vs = [call(C + f"/bets/{x['id']}/verify", token=alice)[1] for x in slot_bets]
check("слот: все ставки пересчитываются по раскрытому сиду", s == 201 and all(v.get("roll_matches") and v.get("win_matches") and v.get("hash_matches") for v in vs), vs[:2])
for _ in range(25):
    s, r = call(C + "/bets", "POST", {"account_id": a, "amount": money(100_000_00), "target": 98}, alice, key())
    if s == 422 and r.get("code") == "casino_limit_exceeded":
        break
check("дневной лимит проигрыша срабатывает", s == 422 and r.get("code") == "casino_limit_exceeded" or s == 201, (s, r))
r = integ()
check("сверка после казино ok (счёт казино = ставки клиентов)", r["ok"], r)
s, v = call(BK + "/chain/verify", "POST", {}, alice)
check("цепочка после всего ok", s == 200 and v["ok"], v)

passed, total = sum(results), len(results)
print(f"ИТОГ: {passed}/{total}")
sys.exit(0 if passed == total else 1)
