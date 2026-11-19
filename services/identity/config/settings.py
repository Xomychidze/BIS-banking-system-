import os
from pathlib import Path

from py_common.env import load_env
from py_common.jsonlog import build_logging_config
from py_common.safety import get_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent
load_env(BASE_DIR)  # ищет .env вверх по дереву (корень api/)
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = get_secret_key(DEBUG)  # вне DEBUG без настоящего ключа сервис не стартует
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
LOGGING = build_logging_config("identity")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "apps.users",
    "apps.kyc",
    "apps.audit",
    "py_common.auditlog",
]
MIDDLEWARE = [
    "py_common.correlation.CorrelationIdMiddleware",
    "py_common.jsonlog.RequestLogMiddleware",  # строго после CorrelationId
    "py_common.middleware.NoStoreMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
# CORS не нужен: в dev фронт ходит через proxy.conf.json, в проде всё за одним Caddy
AUTH_USER_MODEL = "users.User"  # до первой миграции users
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# Миграции идут под owner-ролью (у app-роли нет прав на DDL): DB_MIGRATE_AS_OWNER=1
_OWNER = os.environ.get("DB_MIGRATE_AS_OWNER", "0") == "1"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("IDENTITY_DB_NAME", "identity"),
        "USER": os.environ.get("IDENTITY_DB_OWNER_USER" if _OWNER else "IDENTITY_DB_USER", "identity_owner" if _OWNER else "identity_app"),
        "PASSWORD": os.environ.get("IDENTITY_DB_OWNER_PASSWORD" if _OWNER else "IDENTITY_DB_PASSWORD", ""),
        "HOST": os.environ.get("DB_HOST", "localhost"),
        "PORT": os.environ.get("DB_PORT", "5432"),
    }
}

REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "py_common.problem.problem_exception_handler",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["py_common.drf_auth.JWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
