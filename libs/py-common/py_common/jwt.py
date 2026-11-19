"""JWT ES256: выпуск и проверка access-токена.

Identity выпускает токен приватным ключом (JWT_PRIVATE_KEY), bank и identity
проверяют публичным (JWT_PUBLIC_KEY). Ключи лежат в окружении как PEM,
переводы строк записаны как \\n (их делает scripts/gen_jwt_keys.py).
Статус KYC в токен НЕ кладём: он меняется, его спрашивают у identity.
"""
import os
import time
import uuid

import jwt as pyjwt  # PyJWT

ALGORITHM = "ES256"
ISSUER = "identity"
AUDIENCE = "bank-api"
ACCESS_TTL = 900  # 15 минут
_REQUIRED = ["exp", "iat", "sub", "iss", "aud", "jti", "role"]


class TokenError(Exception):
    """Токен невалиден: подпись, срок, издатель, аудитория, формат."""


def _key(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise RuntimeError(f"{name} не задан (запустите: python scripts/gen_jwt_keys.py)")
    return value.replace("\\n", "\n")


def issue_access_token(sub: str, role: str, ttl: int = ACCESS_TTL, private_key: str | None = None) -> str:
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": str(sub),
        "role": role,
        "iat": now,
        "exp": now + ttl,
        "jti": str(uuid.uuid4()),
    }
    return pyjwt.encode(claims, private_key or _key("JWT_PRIVATE_KEY"), algorithm=ALGORITHM)


def verify_access_token(token: str, public_key: str | None = None) -> dict:
    try:
        return pyjwt.decode(
            token,
            public_key or _key("JWT_PUBLIC_KEY"),
            algorithms=[ALGORITHM],  # жёстко один алгоритм: защита от alg=none и HS256-подмены
            audience=AUDIENCE,
            issuer=ISSUER,
            options={"require": _REQUIRED},
            leeway=5,
        )
    except pyjwt.PyJWTError as exc:
        raise TokenError(type(exc).__name__) from None
