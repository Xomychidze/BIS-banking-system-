"""Ручная проверка identity на живом сервисе (запустите сначала: python scripts/dev.py).

    python scripts/smoke_auth.py            # identity на 127.0.0.1:8002
Только стандартная библиотека. Печатает PASS/FAIL по каждому шагу.
"""
import http.cookiejar
import json
import os
import time
import urllib.error
import urllib.request
import uuid

BASE = "http://127.0.0.1:8002/api/v1"
jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
email, password = f"smoke-{uuid.uuid4().hex[:8]}@example.kz", "correct-horse-battery"


def _json(raw):
    try:
        return json.loads(raw) if raw else None
    except ValueError:  # пришёл не JSON (например HTML страница Django): пусть check() покажет FAIL, а не traceback
        return {"_raw": raw[:80].decode("utf-8", "replace")}


def call(method, path, body=None, token=None, opener=opener):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with opener.open(req) as r:
            raw = r.read()
            return r.status, _json(raw), r.headers
    except urllib.error.HTTPError as e:
        raw = e.read()
        return e.code, _json(raw), e.headers


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra if not cond else "")
    return cond


s, b, _ = call("POST", "/auth/register", {"email": email, "password": password, "full_name": "Smoke"})
check("register 201", s == 201 and b["role"] == "client" and b["kyc_status"] == "none", (s, b))
s, b, _ = call("POST", "/auth/register", {"email": email.upper(), "password": password})
check("duplicate email (другой регистр) -> 422", s == 422 and b["code"] == "validation_error", (s, b))
s, b, _ = call("POST", "/auth/register", {"email": "x@y.kz", "password": "short"})
check("короткий пароль -> 422 с errors", s == 422 and b["errors"][0]["field"] == "password", (s, b))
s, b, _ = call("POST", "/auth/login", {"email": email, "password": "wrong-password-1"})
check("неверный пароль -> 401 unauthorized", s == 401 and b["code"] == "unauthorized", (s, b))
s, b, h = call("POST", "/auth/login", {"email": email, "password": password})
check("login 200 + access", s == 200 and b["expires_in"] == 900, (s, b))
cookie = h.get("Set-Cookie", "")
check("refresh cookie HttpOnly + SameSite=Strict + Path", "HttpOnly" in cookie and "SameSite=Strict" in cookie and "Path=/api/v1/auth" in cookie, cookie)
access = b["access_token"]
s, b, _ = call("GET", "/auth/me", token=access)
check("me 200", s == 200 and b["email"] == email.lower(), (s, b))
s, b, _ = call("GET", "/auth/me")
check("me без токена -> 401", s == 401 and b["code"] == "unauthorized", (s, b))
s, b, _ = call("GET", "/auth/me", token=access + "x")
check("me с битым токеном -> 401", s == 401, (s, b))

old_cookie = next(c for c in jar if c.name == "refresh_token").value
s, b, _ = call("POST", "/auth/refresh", {})
check("refresh 200", s == 200 and "access_token" in b, (s, b))
new_cookie = next(c for c in jar if c.name == "refresh_token").value
check("refresh ротируется (cookie сменилась)", new_cookie != old_cookie)

# параллельный refresh (две вкладки): сразу после ротации старый токен даёт только access, без новой cookie
GRACE = int(os.environ.get("REFRESH_REUSE_GRACE_SECONDS", "5"))
thief = urllib.request.build_opener()
req = urllib.request.Request(BASE + "/auth/refresh", method="POST", data=b"{}")
req.add_header("Content-Type", "application/json")
req.add_header("Cookie", f"refresh_token={old_cookie}")
if GRACE > 0:
    with thief.open(req) as r:
        gb = _json(r.read())
        check("параллельный refresh в окне grace -> 200 без Set-Cookie", r.status == 200 and "access_token" in gb and not r.headers.get("Set-Cookie"), (r.status, gb))
    print(f"... жду {GRACE + 1} с, пока закончится окно grace")
    time.sleep(GRACE + 1)
# повторное предъявление старого refresh после окна = кража: отзывается вся семья
try:
    thief.open(req)
    check("повтор старого refresh -> 401", False)
except urllib.error.HTTPError as e:
    check("повтор старого refresh -> 401", e.code == 401)
s, b, _ = call("POST", "/auth/refresh", {})
check("после reuse новый refresh тоже мёртв (семья отозвана)", s == 401, (s, b))

s, b, h = call("GET", "/nope")
check("404 в формате problem+json", s == 404 and bool(b) and b.get("code") == "not_found", (s, b))
s, _, _ = call("POST", "/auth/logout", {})
check("logout 204", s == 204)
