"""Access tokens: EdDSA-signed JWT, 10 minutes. Refresh tokens: opaque, stored hashed, rotated on use."""

import hashlib
import logging
import secrets
import time
from functools import lru_cache

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.conf import settings

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _private_key() -> Ed25519PrivateKey:
    pem = settings.YX_AUTH.get("JWT_PRIVATE_KEY")
    if pem:
        return serialization.load_pem_private_key(pem.encode(), password=None)
    log.warning("YX_JWT_PRIVATE_KEY not set: using an ephemeral signing key (dev/test only)")
    return Ed25519PrivateKey.generate()


def _encode(claims: dict, ttl: int) -> str:
    now = int(time.time())
    payload = {
        "iss": settings.YX_AUTH["ISSUER"],
        "aud": settings.YX_AUTH["AUDIENCE"],
        "iat": now,
        "exp": now + ttl,
        **claims,
    }
    return jwt.encode(payload, _private_key(), algorithm="EdDSA")


def _decode(token: str, typ: str) -> dict:
    claims = jwt.decode(
        token,
        _private_key().public_key(),
        algorithms=["EdDSA"],
        audience=settings.YX_AUTH["AUDIENCE"],
        issuer=settings.YX_AUTH["ISSUER"],
        options={"require": ["exp", "iat", "sub", "typ"]},
    )
    if claims.get("typ") != typ:
        raise jwt.InvalidTokenError("wrong token type")
    return claims


def issue_access(session) -> str:
    return _encode(
        {
            "typ": "access",
            "sub": str(session.user_id),
            "sid": str(session.id),
            "tid": str(session.tenant_id) if session.tenant_id else None,
            "mid": str(session.membership_id) if session.membership_id else None,
            "amr": session.amr,
        },
        settings.YX_AUTH["ACCESS_TOKEN_TTL_SECONDS"],
    )


def decode_access(token: str) -> dict:
    return _decode(token, "access")


def issue_mfa_challenge(user_id) -> str:
    return _encode(
        {"typ": "mfa", "sub": str(user_id), "jti": secrets.token_hex(8)}, settings.YX_AUTH["MFA_CHALLENGE_TTL_SECONDS"]
    )


def decode_mfa_challenge(token: str) -> dict:
    return _decode(token, "mfa")


def new_refresh_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()
