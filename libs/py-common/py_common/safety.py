"""Безопасные настройки: SECRET_KEY без запасного значения вне DEBUG."""
import os

from django.core.exceptions import ImproperlyConfigured


def get_secret_key(debug: bool) -> str:
    key = os.environ.get("DJANGO_SECRET_KEY", "")
    if debug:
        return key or "dev-only-insecure-key"
    if len(key) < 50 or key.startswith("dev-only"):
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY: при DJANGO_DEBUG=0 нужен настоящий ключ (50+ символов, не dev-only)"
        )
    return key
