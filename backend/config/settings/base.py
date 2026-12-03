"""Base settings shared by every environment. Secrets come from the environment only."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)


SECRET_KEY = env("YX_SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = (env("YX_ALLOWED_HOSTS", "") or "").split(",")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "drf_spectacular",
    # Platform core (always on)
    "yadunex.platform_core.tenancy",
    "yadunex.platform_core.identity",
    "yadunex.platform_core.rbac",
    "yadunex.platform_core.configuration",
    "yadunex.platform_core.audit",
    "yadunex.platform_core.billing",
    "yadunex.platform_core.modules",
    "yadunex.platform_core.numbering",
    "yadunex.platform_core.notify",
    "yadunex.platform_core.search",
    "yadunex.platform_core.files",
    # Business modules (each replaces its catalog placeholder with a full manifest)
    "yadunex.modules.department",
    "yadunex.modules.academics",
    "yadunex.modules.timetable",
    "yadunex.modules.students",
    "yadunex.modules.admissions",
    "yadunex.modules.faculty",
    "yadunex.modules.attendance",
    "yadunex.modules.hr",
    "yadunex.modules.comms",
    "yadunex.modules.documents",
    "yadunex.modules.lms",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "yadunex.platform_core.common.middleware.RequestContextMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
APPEND_SLASH = False

# --- Database -------------------------------------------------------------------------------------
# Two aliases on the SAME database:
#   default -> yadunex_app   (NOBYPASSRLS, not table owner) used by API + workers; RLS applies.
#   owner   -> yadunex_owner (owns tables) used ONLY for migrations / catalog sync.
_DB_COMMON = {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": env("YX_DB_NAME", "yadunex"),
    "HOST": env("YX_DB_HOST", "localhost"),
    "PORT": env("YX_DB_PORT", "5432"),
    "CONN_MAX_AGE": 60,
}
DATABASES = {
    "default": {
        **_DB_COMMON,
        "USER": env("YX_DB_APP_USER", "yadunex_app"),
        "PASSWORD": env("YX_DB_APP_PASSWORD", ""),
        "ATOMIC_REQUESTS": True,
    },
    "owner": {
        **_DB_COMMON,
        "USER": env("YX_DB_OWNER_USER", "yadunex_owner"),
        "PASSWORD": env("YX_DB_OWNER_PASSWORD", ""),
    },
}
DATABASE_ROUTERS = ["yadunex.platform_core.common.dbrouter.YadunexRouter"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Auth -----------------------------------------------------------------------------------------
AUTH_USER_MODEL = "identity.User"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

YX_AUTH = {
    "ACCESS_TOKEN_TTL_SECONDS": 600,
    "REFRESH_TOKEN_TTL_DAYS": 30,
    "REFRESH_TOKEN_ABSOLUTE_DAYS": 90,
    "MFA_CHALLENGE_TTL_SECONDS": 300,
    "MAX_FAILED_LOGINS": 5,
    "LOCKOUT_MINUTES": 15,
    # Native apps older than this are shown a force-update screen (docs/14 §5). Empty = no floor.
    "MIN_APP_VERSION": env("YX_MIN_APP_VERSION", default=""),
    "ISSUER": "yadunex",
    "AUDIENCE": "yadunex-api",
    # PEM-encoded Ed25519 private key. Required in production.
    "JWT_PRIVATE_KEY": env("YX_JWT_PRIVATE_KEY"),
    "PLATFORM_REQUIRE_MFA": True,
    "INVITE_TTL_DAYS": 7,
    "PASSWORD_RESET_TTL_MINUTES": 60,
    "PASSWORD_RESET_COOLDOWN_SECONDS": 60,
}
# Fernet key (urlsafe base64, 32 bytes) for field-level encryption of secrets (MFA seeds, gov IDs).
YX_FIELD_ENCRYPTION_KEY = env("YX_FIELD_ENCRYPTION_KEY")
YX_BILLING = {
    "ISSUER_CODE": env("YX_BILLING_ISSUER", "YX"),
    "FISCAL_YEAR_START_MONTH": 4,
    "PAYMENT_TERMS_DAYS": 7,
    "PAST_DUE_TO_GRACE_DAYS": 7,
    "GRACE_DAYS": 15,
    # Tax provider is jurisdiction-specific (open decision D1). None = no tax lines.
    # Example: {"name": "GST", "rate": "18.00"}
    "TAX": None,
}
YX_PLATFORM_BASE_DOMAIN = env("YX_PLATFORM_BASE_DOMAIN", "yadunex.app")
YX_PUBLIC_APP_URL = env("YX_PUBLIC_APP_URL", "https://app.yadunex.app")

# --- DRF ------------------------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["yadunex.platform_core.identity.authentication.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "EXCEPTION_HANDLER": "yadunex.platform_core.common.errors.problem_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "yadunex.platform_core.common.pagination.DefaultPagination",
    "DEFAULT_THROTTLE_RATES": {"auth": "20/min", "user": "120/min"},
    "UNAUTHENTICATED_USER": None,
}
SPECTACULAR_SETTINGS = {"TITLE": "YADUNEX API", "VERSION": "1.0.0"}

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": env("YX_REDIS_URL", "redis://localhost:6379/0"),
    }
}

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
YX_NOTIFY = {
    "SMS_PROVIDER": env("YX_SMS_PROVIDER", "yadunex.platform_core.notify.providers.LogSmsProvider"),
    "PUSH_PROVIDER": env("YX_PUSH_PROVIDER", "yadunex.platform_core.notify.providers.LogPushProvider"),
}

YX_FILES = {
    "BACKEND": env("YX_FILES_BACKEND", "local"),
    "LOCAL_ROOT": env("YX_FILES_ROOT", str(BASE_DIR / "var" / "files")),
    # Per-purpose upload caps (bytes). A purpose not listed here can't be uploaded.
    "MAX_BYTES": {"document": 25 * 1024**2, "lms": 50 * 1024**2, "attachment": 10 * 1024**2},
}

# Account-sensitive mail (password reset) is sent off the request thread; see common/mail.py.
YX_MAIL_DETACHED = True
DEFAULT_FROM_EMAIL = env("YX_DEFAULT_FROM_EMAIL", "no-reply@yadunex.app")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
