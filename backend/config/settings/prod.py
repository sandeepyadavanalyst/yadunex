from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

for _required in ("YX_SECRET_KEY", "YX_FIELD_ENCRYPTION_KEY", "YX_JWT_PRIVATE_KEY"):
    if not env(_required):  # noqa: F405
        raise ImproperlyConfigured(f"{_required} must be set in production")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
