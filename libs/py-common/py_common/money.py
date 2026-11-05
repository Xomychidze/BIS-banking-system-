"""Money (Алина). Деньги это целые minor units плюс код валюты. float запрещён."""
from dataclasses import dataclass

CURRENCY_EXPONENT = {"KZT": 2, "USD": 2, "EUR": 2}


class MoneyError(ValueError):
    pass


@dataclass(frozen=True)
class Money:
    amount_minor: int
    currency: str

    def __post_init__(self):
        if isinstance(self.amount_minor, bool) or not isinstance(self.amount_minor, int):
            raise MoneyError("amount_minor must be int")
        if self.currency not in CURRENCY_EXPONENT:
            raise MoneyError(f"unknown currency {self.currency}")

    def _check(self, other: "Money") -> None:
        if self.currency != other.currency:
            raise MoneyError("currency mismatch")

    def __add__(self, other: "Money") -> "Money":
        self._check(other)
        return Money(self.amount_minor + other.amount_minor, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        self._check(other)
        return Money(self.amount_minor - other.amount_minor, self.currency)

    def __neg__(self) -> "Money":
        return Money(-self.amount_minor, self.currency)

    def is_zero(self) -> bool:
        return self.amount_minor == 0


# ---- Бүтін сандармен жұмыс (minor units), float жоқ ----


def _need_int(*values) -> None:
    for v in values:
        if isinstance(v, bool) or not isinstance(v, int):
            raise MoneyError("int керек")


def add(a: int, b: int) -> int:
    _need_int(a, b)
    return a + b


def sub(a: int, b: int) -> int:
    _need_int(a, b)
    return a - b


def split(total: int, parts: int) -> list[int]:
    """Соманы жоғалтпай бөледі: split(100, 3) -> [34, 33, 33]."""
    _need_int(total, parts)
    if parts <= 0:
        raise MoneyError("parts оң болуы керек")
    if total < 0:  # қосымша тиын абсолютті мән бойынша алғашқыларға
        return [-x for x in split(-total, parts)]
    base, rem = divmod(total, parts)
    return [base + 1] * rem + [base] * (parts - rem)


def round_half_up(n: int, d: int) -> int:
    """n/d бүтінге дейін, жарты нөлден алыс: round_half_up(5, 2) -> 3,
    round_half_up(-5, 2) -> -3 (Decimal ROUND_HALF_UP сияқты)."""
    _need_int(n, d)
    if d <= 0:
        raise MoneyError("d оң болуы керек")
    if n < 0:
        return -round_half_up(-n, d)
    return (2 * n + d) // (2 * d)


def round_half_even(n: int, d: int) -> int:
    """n/d бүтінге дейін, жарты жұпқа: round_half_even(5, 2) -> 2."""
    _need_int(n, d)
    if d <= 0:
        raise MoneyError("d оң болуы керек")
    q, r = divmod(n, d)
    if 2 * r < d:
        return q
    if 2 * r > d:
        return q + 1
    return q if q % 2 == 0 else q + 1


def split_money(m: Money, parts: int) -> list[Money]:
    return [Money(x, m.currency) for x in split(m.amount_minor, parts)]