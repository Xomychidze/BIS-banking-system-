from datetime import date, timedelta


def days_to_process(current: date, target: date) -> list[date]:
    """Даты по порядку, которые worker обрабатывает по одной транзакции на день."""
    if target <= current:
        return []
    return [current + timedelta(days=i) for i in range(1, (target - current).days + 1)]
