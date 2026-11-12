import os
from pathlib import Path

from py_common.env import load_env

BASE_DIR = Path(__file__).resolve().parent.parent
load_env(BASE_DIR)  # ищет .env вверх по дереву (корень api/)
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only")
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "*" if DEBUG else "localhost").split(",")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "apps.core",
    "apps.lending",
    "apps.fraud",
    "apps.fx",
    "apps.common",
    "py_common.auditlog",
]
MIDDLEWARE = [
    "py_common.correlation.CorrelationIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# Миграции идут под owner-ролью (у app-роли нет прав на DDL): DB_MIGRATE_AS_OWNER=1
_OWNER = os.environ.get("DB_MIGRATE_AS_OWNER", "0") == "1"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("BANK_DB_NAME", "bank"),
        "USER": os.environ.get("BANK_DB_OWNER_USER" if _OWNER else "BANK_DB_USER", "bank_owner" if _OWNER else "bank_app"),
        "PASSWORD": os.environ.get("BANK_DB_OWNER_PASSWORD" if _OWNER else "BANK_DB_PASSWORD", ""),
        "HOST": os.environ.get("DB_HOST", "localhost"),
        "PORT": os.environ.get("DB_PORT", "5432"),
    }
}

REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "py_common.problem.problem_exception_handler",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],  # TODO (Тимур): JWT
    "DEFAULT_PERMISSION_CLASSES": [],
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
