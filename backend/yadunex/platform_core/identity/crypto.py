"""Field-level encryption for secrets (MFA seeds; later government IDs) — docs/03 §7."""

from cryptography.fernet import Fernet
from django.conf import settings


def _fernet() -> Fernet:
    if not settings.YX_FIELD_ENCRYPTION_KEY:
        raise RuntimeError("YX_FIELD_ENCRYPTION_KEY is not configured")
    return Fernet(settings.YX_FIELD_ENCRYPTION_KEY.encode())


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()
