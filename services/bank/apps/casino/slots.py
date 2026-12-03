"""Слот «3 в ряд». Исход берётся из того же честного броска 0..9999, что и в костях (fair.roll),
поэтому проверяется так же: раскрыли сид, пересчитали бросок, получили те же барабаны.

Таблица выплат задана диапазонами броска (сумма вероятностей даёт RTP 97%):
  777 ×50 (0.20%), 💎💎💎 ×20 (0.50%), 🔔🔔🔔 ×10 (1.50%), 🍋🍋🍋 ×5 (3.00%), 🍒🍒🍒 ×3 (5.00%),
  две 🍒 ×1.5 (12%), любая пара ×1.4 (10%), иначе проигрыш (67.80%).
Возврата «в ноль» нет: проводка с нулевой суммой в ledger запрещена, поэтому любой исход это выигрыш или проигрыш."""

SYMBOLS = ["cherry", "lemon", "bell", "diamond", "seven"]  # индексы 0..4
RTP_PERCENT = 97
MAX_MULTIPLIER = 50

# (до какого броска не включая, множитель в сотых, название)
_TABLE = [
    (20, 5000, "three_seven"),
    (70, 2000, "three_diamond"),
    (220, 1000, "three_bell"),
    (520, 500, "three_lemon"),
    (1020, 300, "three_cherry"),
    (2220, 150, "two_cherry"),
    (3220, 140, "pair"),
]
PAYTABLE = [
    {"combo": "seven seven seven", "multiplier": 50, "chance_percent": 0.2},
    {"combo": "diamond diamond diamond", "multiplier": 20, "chance_percent": 0.5},
    {"combo": "bell bell bell", "multiplier": 10, "chance_percent": 1.5},
    {"combo": "lemon lemon lemon", "multiplier": 5, "chance_percent": 3.0},
    {"combo": "cherry cherry cherry", "multiplier": 3, "chance_percent": 5.0},
    {"combo": "две cherry", "multiplier": 1.5, "chance_percent": 12.0},
    {"combo": "любая пара", "multiplier": 1.4, "chance_percent": 10.0},
]


def outcome(roll: int) -> tuple[int, str]:
    """(множитель в сотых, название исхода). 0 это проигрыш."""
    for upto, mult, name in _TABLE:
        if roll < upto:
            return mult, name
    return 0, "lose"


def payout(amount_minor: int, roll: int) -> int:
    return amount_minor * outcome(roll)[0] // 100


def reels(roll: int) -> list[int]:
    """Три барабана (индексы SYMBOLS), однозначно определяются броском."""
    _, name = outcome(roll)
    triple = {"three_seven": 4, "three_diamond": 3, "three_bell": 2, "three_lemon": 1, "three_cherry": 0}
    if name in triple:
        return [triple[name]] * 3
    odd_pos = (roll // 20) % 3
    if name == "two_cherry":
        out = [0, 0, 0]
        out[odd_pos] = 1 + (roll // 3) % 4  # не вишня
        return out
    if name == "pair":
        s = 1 + roll % 4  # пара не из вишен
        out = [s, s, s]
        out[odd_pos] = (s + 1 + (roll // 4) % 4) % 5  # отличается от s
        return out
    a = roll % 5
    b = (a + 1 + (roll // 5) % 4) % 5
    rest = [x for x in range(5) if x not in (a, b)]
    c = rest[(roll // 20) % 3]
    return [a, b, c]
