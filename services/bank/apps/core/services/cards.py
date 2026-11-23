"""Номера карт: генерация с контрольной цифрой Luhn и HMAC для поиска."""
import hashlib
import hmac
import os
import secrets

BRANDS = {"visa": "404800", "mastercard": "510000"}  # тестовые BIN


def luhn_check_digit(partial: str) -> str:
    total = 0
    for i, ch in enumerate(reversed(partial)):
        d = int(ch)
        if i % 2 == 0:  # позиция справа после добавления контрольной цифры
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - total % 10) % 10)


def luhn_valid(number: str) -> bool:
    return number.isdigit() and len(number) >= 12 and luhn_check_digit(number[:-1]) == number[-1]


def generate_pan(brand: str) -> str:
    bin_ = BRANDS[brand]
    body = bin_ + "".join(secrets.choice("0123456789") for _ in range(9))
    return body + luhn_check_digit(body)


def pan_hash(pan: str) -> str:
    key = os.environ.get("CARD_HASH_KEY") or os.environ.get("DJANGO_SECRET_KEY", "dev-only")
    return hmac.new(key.encode(), pan.encode(), hashlib.sha256).hexdigest()


def generate_cvv() -> str:
    return f"{secrets.randbelow(1000):03d}"
