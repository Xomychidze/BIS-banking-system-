"""Генерирует пару ключей ES256 для JWT и дописывает их в .env (один раз).

    python scripts/gen_jwt_keys.py            # дописать, если ключей ещё нет
    python scripts/gen_jwt_keys.py --force    # заменить (все выданные токены станут недействительны)

Нужен пакет cryptography (ставится вместе с PyJWT[crypto]).
"""
import re
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

ENV = Path(__file__).resolve().parent.parent / ".env"


def main() -> None:
    force = "--force" in sys.argv
    text = ENV.read_text(encoding="utf-8") if ENV.exists() else ""
    if "JWT_PRIVATE_KEY=" in text and not force:
        print(".env: ключи JWT уже есть (используйте --force, чтобы заменить)")
        return
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()
    lines = [l for l in text.splitlines() if not re.match(r"\s*JWT_(PRIVATE|PUBLIC)_KEY=", l)]
    lines += [
        "JWT_PRIVATE_KEY=" + private.strip().replace("\n", "\\n"),
        "JWT_PUBLIC_KEY=" + public.strip().replace("\n", "\\n"),
    ]
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Ключи записаны в {ENV}. Приватный ключ нужен только identity; не коммитьте .env")


if __name__ == "__main__":
    main()
