"""Ограничитель частоты запросов: скользящее окно в памяти процесса.
Лимит считается на процесс (gunicorn -w 2 даёт до 2x), для демо-защиты от залпа этого достаточно.
RATE_LIMIT_TRANSFERS=<запросов в минуту> (0 — выключить)."""
import os
import threading
import time

from py_common.problem import ProblemError

_lock = threading.Lock()
_hits: dict[str, list[float]] = {}


def check(key: str, limit: int, window: float = 60.0) -> None:
    if limit <= 0:
        return
    now = time.monotonic()
    with _lock:
        q = [t for t in _hits.get(key, ()) if now - t < window]
        if len(q) >= limit:
            _hits[key] = q
            retry = int(window - (now - q[0])) + 1
            raise ProblemError(
                "rate_limited", "Слишком много запросов", 429,
                detail=f"Не больше {limit} запросов в минуту. Повторите через {retry} с.",
                headers={"Retry-After": str(retry)},
            )
        q.append(now)
        _hits[key] = q
        if len(_hits) > 10_000:  # не копим мусор
            for k in [k for k, v in _hits.items() if not v or now - v[-1] >= window]:
                _hits.pop(k, None)


def transfers_limit() -> int:
    return int(os.environ.get("RATE_LIMIT_TRANSFERS", "60"))
