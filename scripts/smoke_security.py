"""Проверка авторизации «как атакующий» на живых сервисах (сначала: python scripts/dev.py).

    python scripts/smoke_security.py

Подделывает токены (alg=none, чужой ключ, чужой aud/iss, просрочка), проверяет, что bank и identity их
отвергают, что role нельзя получить через регистрацию, что вход защищён от перебора, а ответы с токенами
не кэшируются. Нужны PyJWT и cryptography (есть в requirements.txt). Код выхода 1, если что-то упало.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import jwt as pyjwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

ROOT = Path(__file__).resolve().parent.parent
for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.startswith("#"):
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
PRIV = os.environ["JWT_PRIVATE_KEY"].replace("\\n", "\n")
PUB = os.environ["JWT_PUBLIC_KEY"].replace("\\n", "\n")
ID, BK = "http://127.0.0.1:8002/api/v1", "http://127.0.0.1:8001/api/v1"
MAX_FAIL = int(os.environ.get("LOGIN_MAX_FAILURES", "5"))


def call(url, method="GET", body=None, headers=None, cookie=None):
    h = dict(headers or {})
    if body is not None:
        h["Content-Type"] = "application/json"
    if cookie:
        h["Cookie"] = cookie
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None, headers=h)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def js(raw):
    try:
        return json.loads(raw)
    except ValueError:
        return None


results = []


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name, "" if ok else extra)


def new_user():
    email, pw = f"sec{uuid.uuid4().hex[:8]}@example.com", "correct-horse-battery"
    s, raw, _ = call(ID + "/auth/register", "POST", {"email": email, "password": pw, "full_name": "S"})
    assert s == 201, (s, raw)
    return email, pw


# --- регистрация и права
email, pw = new_user()
s, raw, _ = call(ID + "/auth/register", "POST",
                 {"email": f"x{uuid.uuid4().hex[:6]}@example.com", "password": pw, "role": "admin", "kyc_status": "approved"})
u = js(raw)
check("register игнорирует role и kyc_status из тела", s == 201 and u["role"] == "client" and u["kyc_status"] == "none", u)
s, raw, _ = call(ID + "/auth/register", "POST", {"email": f"y{uuid.uuid4().hex[:6]}@example.com", "password": "password123"})
check("частый пароль отклонён (422)", s == 422, (s, raw[:120]))

# --- заголовки ответа с токеном
s, raw, h = call(ID + "/auth/login", "POST", {"email": email, "password": pw})
access, cookie = js(raw)["access_token"], h.get("Set-Cookie", "").split(";")[0]
check("login: Cache-Control no-store", "no-store" in (h.get("Cache-Control") or ""), h.get("Cache-Control"))
check("login: X-Content-Type-Options и X-Frame-Options", h.get("X-Content-Type-Options") == "nosniff" and h.get("X-Frame-Options"))

# --- bank принимает токен identity, остальное нет
s, _, _ = call(BK + "/fx/rates")
check("bank без токена -> 401", s == 401, s)
s, _, _ = call(BK + "/fx/rates", headers={"Authorization": "Bearer " + access})
check("bank с токеном identity -> 200", s == 200, s)

now = int(time.time())
base = {"iss": "identity", "aud": "bank-api", "sub": str(uuid.uuid4()), "role": "admin", "iat": now, "exp": now + 600, "jti": "x"}


def rejected(name, token):
    for url in (ID + "/auth/me", BK + "/fx/rates"):
        s, _, _ = call(url, headers={"Authorization": "Bearer " + token})
        if s != 401:
            check(name, False, f"{url} -> {s}")
            return
    check(name, True)


other_key = ec.generate_private_key(ec.SECP256R1()).private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
no_jti = {k: v for k, v in base.items() if k != "jti"}
rejected("alg=none отклонён", pyjwt.encode(base, None, algorithm="none"))
rejected("просроченный токен отклонён", pyjwt.encode({**base, "exp": now - 100}, PRIV, algorithm="ES256"))
rejected("чужой aud отклонён", pyjwt.encode({**base, "aud": "other"}, PRIV, algorithm="ES256"))
rejected("чужой iss отклонён", pyjwt.encode({**base, "iss": "evil"}, PRIV, algorithm="ES256"))
rejected("токен без jti отклонён", pyjwt.encode(no_jti, PRIV, algorithm="ES256"))
rejected("подпись чужим ключом отклонена", pyjwt.encode(base, other_key, algorithm="ES256"))
rejected("мусор вместо токена отклонён", "abc.def.ghi")
# HS256 с публичным ключом как секретом (классическая подмена алгоритма): собираем токен вручную
import base64, hashlib, hmac  # noqa: E402
b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
signing = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()) + "." + b64(json.dumps(base).encode())
rejected("подмена алгоритма HS256 отклонена", signing + "." + b64(hmac.new(PUB.encode(), signing.encode(), hashlib.sha256).digest()))
s, _, _ = call(ID + "/auth/me", headers={"Authorization": "Bearer " + pyjwt.encode(base, PRIV, algorithm="ES256")})
check("валидный токен несуществующего пользователя на /me -> 401", s == 401, s)

# --- защита входа от перебора
victim, vpw = new_user()
codes = [call(ID + "/auth/login", "POST", {"email": victim, "password": f"wrong-password-{i}"})[0] for i in range(MAX_FAIL)]
check(f"первые {MAX_FAIL} неверных паролей -> 401", set(codes) == {401}, codes)
s, raw, h = call(ID + "/auth/login", "POST", {"email": victim, "password": "wrong-again"})
check("следующая попытка -> 429 + Retry-After", s == 429 and h.get("Retry-After") and js(raw)["code"] == "rate_limited", (s, h.get("Retry-After")))
s, _, _ = call(ID + "/auth/login", "POST", {"email": victim, "password": vpw})
check("верный пароль во время блокировки тоже 429", s == 429, s)
s, _, _ = call(ID + "/auth/login", "POST", {"email": email, "password": pw})
check("другой аккаунт не заблокирован", s == 200, s)
ghost = f"ghost{uuid.uuid4().hex[:6]}@example.com"
codes = [call(ID + "/auth/login", "POST", {"email": ghost, "password": "wrong-password-x"})[0] for _ in range(MAX_FAIL + 1)]
check("несуществующий email блокируется так же (нет перечисления)", codes[-1] == 429 and set(codes[:-1]) == {401}, codes)

# --- формат ошибок
s, raw, h = call(ID + "/auth/login", "GET")
check("GET /auth/login -> 405 problem+json", s == 405 and "problem+json" in (h.get("Content-Type") or ""), (s, h.get("Content-Type")))
s, _, _ = call(ID + "/auth/register", "POST", {"email": "x@y.zz", "password": "a" * 5000})
check("огромный пароль -> 422", s == 422, s)

print(f"\nИТОГ: {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
