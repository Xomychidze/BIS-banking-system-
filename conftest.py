"""Одна общая настройка Django для всех тестов без БД (лежит в корне репозитория).

Раньше settings.configure() вызывали в разных тестах, и побеждал тот, кто первым
попал в сессию. Теперь настройки одни, с тем же обработчиком ошибок, что и в сервисах.
"""
import django
from django.conf import settings

if not settings.configured:
    settings.configure(
        SECRET_KEY="test-only-secret",
        DEFAULT_CHARSET="utf-8",
        USE_I18N=False,
        USE_TZ=True,
        INSTALLED_APPS=[],
        REST_FRAMEWORK={
            "EXCEPTION_HANDLER": "py_common.problem.problem_exception_handler",
            "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
            "DEFAULT_AUTHENTICATION_CLASSES": [],
            "DEFAULT_PERMISSION_CLASSES": [],
            "UNAUTHENTICATED_USER": None,  # иначе DRF импортирует django.contrib.auth.models
        },
    )
    django.setup()
