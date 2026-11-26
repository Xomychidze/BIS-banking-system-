"""Правила антифрода: чистые функции, в БД не ходят. Каждое возвращает RuleResult или None.

Суммы в минорных единицах (тиыны). Пороги заданы для KZT; для другой валюты сравнение идёт по тем же числам (демо).
"""
from dataclasses import dataclass

LIMIT_AMOUNT_MINOR = 400_000_00        # 400 000 ₸: крупный перевод (задержка)
HIGH_AMOUNT_MINOR = 5_000_000_00       # 5 000 000 ₸: очень крупный, сразу на отказ
MAX_PER_10MIN = 3                      # больше 3 переводов за 10 минут: частота
DAILY_SUM_LIMIT_MINOR = 3_000_000_00   # сумма за 24 часа
NEW_RECIPIENT_MINOR = 300_000_00       # новому получателю выше 300 000 ₸
NEW_ACCOUNT_DAYS = 1                   # счёту младше суток: осторожнее


@dataclass(frozen=True)
class RuleResult:
    score: int
    code: str
    explanation: str


def rule_large_amount(ctx):
    a = ctx.amount.amount_minor
    if a >= HIGH_AMOUNT_MINOR:
        return RuleResult(80, "amount_very_high", "Сумма перевода выше максимального порога")
    if a >= LIMIT_AMOUNT_MINOR:
        return RuleResult(40, "amount_high", "Крупная сумма перевода")
    return None


def rule_velocity(ctx):
    if ctx.transfers_last_10min >= MAX_PER_10MIN:
        return RuleResult(40, "velocity_10min", "Слишком много переводов за 10 минут")
    return None


def rule_daily_sum(ctx):
    if ctx.amount_sum_last_24h_minor + ctx.amount.amount_minor > DAILY_SUM_LIMIT_MINOR:
        return RuleResult(40, "daily_sum", "Сумма переводов за сутки выше лимита")
    return None


def rule_new_recipient(ctx):
    if ctx.recipient_is_new and ctx.amount.amount_minor >= NEW_RECIPIENT_MINOR:
        return RuleResult(30, "new_recipient_large", "Первый крупный перевод новому получателю")
    return None


def rule_new_account(ctx):
    if ctx.sender_account_age_days < NEW_ACCOUNT_DAYS and ctx.amount.amount_minor >= NEW_RECIPIENT_MINOR:
        return RuleResult(5, "new_account", "Счёт отправителя открыт менее суток назад")
    return None


ALL_RULES = (rule_large_amount, rule_velocity, rule_daily_sum, rule_new_recipient, rule_new_account)
