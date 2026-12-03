"""Provably fair: исход определяется сидами и номером ставки, подделать его после ставки нельзя.

1. Банк заранее показывает sha256(server_seed): сид уже выбран и не изменится.
2. Клиент задаёт client_seed, банк не может подогнать исход под него.
3. roll = HMAC-SHA256(server_seed, "client_seed:nonce"), берём 32 бита, отбрасываем «хвост» (без перекоса) и берём остаток от 10000.
4. После замены сида банк раскрывает server_seed: любой пересчитает все ставки и сверит sha256.
Выигрыш, если roll < target*100. Выплата amount*99/target (RTP 99%, преимущество банка 1%)."""
import hashlib
import hmac
import secrets

RTP_NUM = 99  # выплата = amount * 99 // target
LIMIT = 4_294_960_000  # наибольшее кратное 10000 не больше 2^32: выше значения отбрасываем, чтобы не было перекоса


def new_server_seed() -> str:
    return secrets.token_hex(32)


def seed_hash(server_seed: str) -> str:
    return hashlib.sha256(server_seed.encode("utf-8")).hexdigest()


def roll(server_seed: str, client_seed: str, nonce: int) -> int:
    """Бросок 0..9999 (сотые доли процента)."""
    for cursor in range(8):  # 8 попыток из одного HMAC на 64 hex-символа; вероятность отказа каждой ~1.6e-6
        digest = hmac.new(server_seed.encode("utf-8"), f"{client_seed}:{nonce}:{cursor}".encode("utf-8"), hashlib.sha256).hexdigest()
        value = int(digest[:8], 16)
        if value < LIMIT:
            return value % 10000
    return int(digest[8:16], 16) % 10000  # практически недостижимо


def is_win(roll_value: int, target: int) -> bool:
    return roll_value < target * 100


def payout(amount_minor: int, target: int) -> int:
    """Сколько вернуть клиенту при выигрыше (с учётом ставки)."""
    return amount_minor * RTP_NUM // target
