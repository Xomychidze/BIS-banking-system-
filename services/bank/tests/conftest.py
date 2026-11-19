from django.conf import settings

# Лёгкая настройка Django, чтобы тестировать view без базы данных.
if not settings.configured:
    settings.configure(DEFAULT_CHARSET="utf-8")