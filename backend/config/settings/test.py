from .base import *  # noqa: F403

SECRET_KEY = "test-secret-key"
ALLOWED_HOSTS = ["*"]
DATABASES["default"]["TEST"] = {"NAME": "test_yadunex"}  # noqa: F405
DATABASES["owner"]["TEST"] = {"NAME": "test_yadunex"}  # noqa: F405
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
YX_MAIL_DETACHED = False  # deterministic outbox in unit tests
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # speed only; prod uses Argon2id
YX_FIELD_ENCRYPTION_KEY = "dGVzdC1vbmx5LWZpZWxkLWtleS0wMTIzNDU2Nzg5MDE="
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {"auth": "1000/min", "user": "10000/min"}  # noqa: F405
DATABASES["default"]["PASSWORD"] = env("YX_DB_APP_PASSWORD", "yadunex_app_dev")  # noqa: F405
DATABASES["owner"]["PASSWORD"] = env("YX_DB_OWNER_PASSWORD", "yadunex_owner_dev")  # noqa: F405

import tempfile  # noqa: E402

YX_FILES = {**YX_FILES, "LOCAL_ROOT": tempfile.mkdtemp(prefix="yx-files-")}  # noqa: F405
