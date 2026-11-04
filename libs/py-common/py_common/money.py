"""ЗАГЛУШКА Money. Алина заменяет полноценной версией (allocate, округление, курсы).
Деньги это целые minor units плюс код валюты. float запрещён."""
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
