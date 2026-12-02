from .base import *  # noqa: F403

DEBUG = True
SECRET_KEY = SECRET_KEY or "dev-insecure-secret-key-change-me"  # noqa: F405
ALLOWED_HOSTS = ["*"]
EMAIL_BACKEND = env("YX_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")  # noqa: F405
EMAIL_FILE_PATH = env("YX_EMAIL_FILE_PATH", "/tmp/yadunex-mail")  # noqa: F405, S108
YX_FIELD_ENCRYPTION_KEY = YX_FIELD_ENCRYPTION_KEY or "ZGV2LW9ubHktZmllbGQta2V5LWNoYW5nZS1tZS0zMjE="  # noqa: F405
YX_AUTH["PLATFORM_REQUIRE_MFA"] = False  # noqa: F405
DATABASES["default"]["PASSWORD"] = DATABASES["default"]["PASSWORD"] or "yadunex_app_dev"  # noqa: F405
DATABASES["owner"]["PASSWORD"] = DATABASES["owner"]["PASSWORD"] or "yadunex_owner_dev"  # noqa: F405
