import base64
import json
import time

import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from py_common.jwt import ACCESS_TTL, TokenError, issue_access_token, verify_access_token


def _pair():
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()
    return private, public


PRIV, PUB = _pair()
OTHER_PRIV, OTHER_PUB = _pair()


def test_roundtrip_has_expected_claims():
    token = issue_access_token("user-1", "client", private_key=PRIV)
    claims = verify_access_token(token, public_key=PUB)
    assert claims["sub"] == "user-1" and claims["role"] == "client"
    assert claims["exp"] - claims["iat"] == ACCESS_TTL
    assert claims["iss"] == "identity" and claims["aud"] == "bank-api" and claims["jti"]
    assert "kyc_status" not in claims  # KYC в токен не кладём


def test_header_is_es256():
    token = issue_access_token("u", "client", private_key=PRIV)
    assert pyjwt.get_unverified_header(token)["alg"] == "ES256"


def test_expired_token_is_rejected():
    token = issue_access_token("u", "client", ttl=-60, private_key=PRIV)
    with pytest.raises(TokenError):
        verify_access_token(token, public_key=PUB)


def test_token_signed_with_other_key_is_rejected():
    token = issue_access_token("u", "client", private_key=OTHER_PRIV)
    with pytest.raises(TokenError):
        verify_access_token(token, public_key=PUB)


def test_tampered_payload_is_rejected():
    head, payload, sig = issue_access_token("u", "client", private_key=PRIV).split(".")
    data = json.loads(base64.urlsafe_b64decode(payload + "=="))
    data["role"] = "admin"
    forged = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()
    with pytest.raises(TokenError):
        verify_access_token(f"{head}.{forged}.{sig}", public_key=PUB)


def test_alg_none_is_rejected():
    now = int(time.time())
    claims = {"iss": "identity", "aud": "bank-api", "sub": "u", "role": "admin", "iat": now, "exp": now + 900, "jti": "x"}
    token = pyjwt.encode(claims, key=None, algorithm="none")
    with pytest.raises(TokenError):
        verify_access_token(token, public_key=PUB)


def test_hs256_signed_with_public_key_is_rejected():
    # классическая подмена алгоритма: подпись HMAC, ключом служит публичный ключ
    now = int(time.time())
    claims = {"iss": "identity", "aud": "bank-api", "sub": "u", "role": "admin", "iat": now, "exp": now + 900, "jti": "x"}
    forged = pyjwt.encode(claims, "x" * 40, algorithm="HS256")
    with pytest.raises(TokenError):
        verify_access_token(forged, public_key=PUB)


def test_missing_required_claim_is_rejected():
    now = int(time.time())
    claims = {"iss": "identity", "aud": "bank-api", "sub": "u", "iat": now, "exp": now + 900, "jti": "x"}  # нет role
    token = pyjwt.encode(claims, PRIV, algorithm="ES256")
    with pytest.raises(TokenError):
        verify_access_token(token, public_key=PUB)


def test_wrong_audience_is_rejected():
    now = int(time.time())
    claims = {"iss": "identity", "aud": "other", "sub": "u", "role": "client", "iat": now, "exp": now + 900, "jti": "x"}
    with pytest.raises(TokenError):
        verify_access_token(pyjwt.encode(claims, PRIV, algorithm="ES256"), public_key=PUB)


def test_garbage_is_rejected():
    with pytest.raises(TokenError):
        verify_access_token("not-a-jwt", public_key=PUB)
