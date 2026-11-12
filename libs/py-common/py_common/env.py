"""Минимальная загрузка .env без внешних зависимостей. Уже заданные переменные не трогает."""
import os
from pathlib import Path


def load_env(start: Path, filename: str = ".env") -> Path | None:
    for d in [start, *start.parents]:
        f = d / filename
        if f.is_file():
            for line in f.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))
            return f
    return None
