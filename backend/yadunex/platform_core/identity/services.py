"""Authentication flows (FR-IAM-003..008): password + TOTP MFA, rotating refresh tokens with reuse
detection, lockout, session listing/revocation and secure institute switching."""

import hashlib
import logging
from datetime import timedelta

import jwt
import pyotp
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.utils import timezone

from yadunex.platform_core.common.errors import InvalidCredentials, NotFoundError, ValidationFailed
from yadunex.platform_core.common.request_context import get_request_meta

from . import crypto, tokens
from .models import AuthSession, LoginEvent, MfaFactor, PasswordResetToken, RetiredRefreshToken, User

log = logging.getLogger("yadunex.security")
_DUMMY_HASH = None


def _cfg(key):
    return settings.YX_AUTH[key]


def _identifier_hash(identifier: str) -> str:
    return hashlib.sha256(identifier.encode()).hexdigest()


def _event(user, identifier: str, outcome: str) -> None:
    meta = get_request_meta()
    LoginEvent.objects.create(
        user=user, identifier_hash=_identifier_hash(identifier), outcome=outcome, ip=meta.ip, user_agent=meta.user_agent
    )


def security_event(kind: str, **details) -> None:
    log.warning("security_event %s %s", kind, {k: str(v) for k, v in details.items()})


def find_user(identifier: str) -> User | None:
    ident = identifier.strip().lower()
    if "@" in ident:
        return User.objects.filter(email=ident).first()
    return User.objects.filter(phone_e164=identifier.strip()).first()


def authenticate_password(identifier: str, password: str) -> User:
    """Runs its own transactions (the auth views are non-atomic) so that failed-attempt bookkeeping
    is committed even though the request ends in an error."""
    global _DUMMY_HASH
    failed = False
    with transaction.atomic():
        user = find_user(identifier)
        now = timezone.now()
        if user is None:
            _DUMMY_HASH = _DUMMY_HASH or make_password("timing-equalizer")
            from django.contrib.auth.hashers import check_password

            check_password(password, _DUMMY_HASH)  # equalize timing for unknown identifiers
            _event(None, identifier, "unknown_identifier")
            failed = True
        else:
            user = User.objects.select_for_update().get(pk=user.pk)
            if user.locked_until and user.locked_until > now:
                _event(user, identifier, "locked")
                failed = True
            elif not user.is_active or not user.has_usable_password() or not user.check_password(password):
                user.failed_login_count += 1
                if user.failed_login_count >= _cfg("MAX_FAILED_LOGINS"):
                    user.locked_until = now + timedelta(minutes=_cfg("LOCKOUT_MINUTES"))
                    user.failed_login_count = 0
                    security_event("account_locked", user=user.id)
                user.save(update_fields=["failed_login_count", "locked_until"])
                _event(user, identifier, "bad_password")
                failed = True
            else:
                user.failed_login_count = 0
                user.locked_until = None
                user.last_login = now
                user.save(update_fields=["failed_login_count", "locked_until", "last_login"])
                _event(user, identifier, "password_ok")
    if failed:
        raise InvalidCredentials()
    return user


def confirmed_totp(user: User) -> MfaFactor | None:
    return MfaFactor.objects.filter(user=user, type=MfaFactor.Type.TOTP, confirmed_at__isnull=False).first()


def _bind_tenant(session: AuthSession, institute_id) -> None:
    """Bind a session to an institute ONLY if the user has an active membership there."""
    from yadunex.platform_core.common.context import user_db_context
    from yadunex.platform_core.tenancy.models import Institute, Membership

    institute = Institute.objects.filter(id=institute_id).first()
    membership_id = None
    if institute is not None and institute.allows_login:
        with user_db_context(session.user_id):
            membership_id = (
                Membership.unscoped.filter(
                    tenant_id=institute.id, user_id=session.user_id, status=Membership.Status.ACTIVE
                )
                .values_list("id", flat=True)
                .first()
            )
    if membership_id is None:
        security_event("institute_switch_denied", user=session.user_id, institute=institute_id)
        raise NotFoundError("Institute not found")  # no existence oracle
    session.tenant_id = institute.id
    session.membership_id = membership_id


def _tokens(session: AuthSession, refresh_raw: str) -> dict:
    return {
        "token_type": "Bearer",
        "access_token": tokens.issue_access(session),
        "expires_in": _cfg("ACCESS_TOKEN_TTL_SECONDS"),
        "refresh_token": refresh_raw,
        "session_id": str(session.id),
        "institute_id": str(session.tenant_id) if session.tenant_id else None,
    }


@transaction.atomic
def start_session(
    user: User, *, amr: list[str], client_type: str = "web", device_name: str = "", institute_id=None
) -> dict:
    meta = get_request_meta()
    now = timezone.now()
    raw, digest = tokens.new_refresh_token()
    absolute = now + timedelta(days=_cfg("REFRESH_TOKEN_ABSOLUTE_DAYS"))
    session = AuthSession(
        user=user,
        refresh_token_hash=digest,
        client_type=client_type,
        device_name=device_name,
        user_agent=meta.user_agent,
        ip=meta.ip,
        amr=amr,
        last_used_at=now,
        expires_at=min(now + timedelta(days=_cfg("REFRESH_TOKEN_TTL_DAYS")), absolute),
        absolute_expires_at=absolute,
    )
    if institute_id:
        _bind_tenant(session, institute_id)
    session.save()
    return _tokens(session, raw)


def login(identifier: str, password: str, *, client_type="web", device_name="", institute_id=None) -> dict:
    user = authenticate_password(identifier, password)
    if confirmed_totp(user):
        return {"mfa_required": True, "mfa_token": tokens.issue_mfa_challenge(user.id)}
    return start_session(user, amr=["pwd"], client_type=client_type, device_name=device_name, institute_id=institute_id)


def verify_totp(factor: MfaFactor, code: str) -> bool:
    totp = pyotp.TOTP(crypto.decrypt(factor.secret_encrypted))
    now_code = totp.timecode(timezone.now())
    for timecode in (now_code - 1, now_code, now_code + 1):
        if timecode > factor.last_used_timecode and pyotp.utils.strings_equal(str(code), totp.generate_otp(timecode)):
            MfaFactor.objects.filter(pk=factor.pk).update(last_used_timecode=timecode)
            return True
    return False


def complete_mfa(mfa_token: str, code: str, *, client_type="web", device_name="", institute_id=None) -> dict:
    try:
        claims = tokens.decode_mfa_challenge(mfa_token)
    except jwt.PyJWTError:
        raise InvalidCredentials() from None
    user = User.objects.filter(id=claims["sub"]).first()
    factor = confirmed_totp(user) if user else None
    if factor is None or not user.is_active:
        raise InvalidCredentials()
    with transaction.atomic():
        factor = MfaFactor.objects.select_for_update().get(pk=factor.pk)
        ok = verify_totp(factor, code)
        if not ok:
            _event(user, user.email or "", "mfa_failed")
    if not ok:
        raise InvalidCredentials()
    return start_session(
        user, amr=["pwd", "otp"], client_type=client_type, device_name=device_name, institute_id=institute_id
    )


def refresh(raw: str) -> dict:
    digest = tokens.hash_token(raw)
    now = timezone.now()
    with transaction.atomic():
        retired = RetiredRefreshToken.objects.filter(token_hash=digest).first()
        if retired is not None:
            # A rotated token was replayed: assume theft and revoke the whole session family.
            # Committed before raising (the refresh view is non-atomic).
            AuthSession.objects.filter(pk=retired.session_id, revoked_at__isnull=True).update(
                revoked_at=now, revoke_reason="refresh_token_reuse"
            )
            security_event("refresh_token_reuse", session=retired.session_id)
    if retired is not None:
        raise InvalidCredentials()
    return _rotate(digest, now)


@transaction.atomic
def _rotate(digest: str, now) -> dict:
    session = AuthSession.objects.select_for_update().filter(refresh_token_hash=digest).first()
    if session is None:
        raise InvalidCredentials()
    if (
        session.revoked_at
        or session.expires_at <= now
        or session.absolute_expires_at <= now
        or not session.user.is_active
    ):
        raise InvalidCredentials()
    if session.tenant_id:
        try:
            _bind_tenant(session, session.tenant_id)
        except NotFoundError:
            session.tenant_id = None
            session.membership_id = None
    RetiredRefreshToken.objects.create(token_hash=digest, session=session)
    new_raw, new_digest = tokens.new_refresh_token()
    session.refresh_token_hash = new_digest
    session.last_used_at = now
    session.expires_at = min(now + timedelta(days=_cfg("REFRESH_TOKEN_TTL_DAYS")), session.absolute_expires_at)
    session.save()
    return _tokens(session, new_raw)


@transaction.atomic
def switch_institute(session: AuthSession, institute_id) -> dict:
    session = AuthSession.objects.select_for_update().get(pk=session.pk)
    _bind_tenant(session, institute_id)
    RetiredRefreshToken.objects.create(token_hash=session.refresh_token_hash, session=session)
    raw, digest = tokens.new_refresh_token()
    session.refresh_token_hash = digest
    session.save()
    return _tokens(session, raw)


def revoke_session(session: AuthSession, reason: str = "logout") -> None:
    AuthSession.objects.filter(pk=session.pk, revoked_at__isnull=True).update(
        revoked_at=timezone.now(), revoke_reason=reason
    )


# --- TOTP enrollment ---------------------------------------------------------------------------
@transaction.atomic
def enroll_totp(user: User) -> dict:
    if confirmed_totp(user):
        raise ValidationFailed("Authenticator app is already enabled")
    secret = pyotp.random_base32()
    MfaFactor.objects.update_or_create(
        user=user,
        type=MfaFactor.Type.TOTP,
        defaults={"secret_encrypted": crypto.encrypt(secret), "confirmed_at": None, "last_used_timecode": 0},
    )
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email or user.phone_e164, issuer_name="YADUNEX")
    return {"secret": secret, "otpauth_uri": uri}


@transaction.atomic
def confirm_totp(user: User, session: AuthSession, code: str) -> None:
    factor = (
        MfaFactor.objects.select_for_update()
        .filter(user=user, type=MfaFactor.Type.TOTP, confirmed_at__isnull=True)
        .first()
    )
    if factor is None:
        raise NotFoundError("No pending authenticator enrollment")
    if not verify_totp(factor, code):
        raise ValidationFailed(errors=[{"field": "code", "code": "invalid", "message": "Invalid code"}])
    factor.confirmed_at = timezone.now()
    factor.save(update_fields=["confirmed_at", "updated_at"])
    if "otp" not in session.amr:
        session.amr = [*session.amr, "otp"]
        session.save(update_fields=["amr", "updated_at"])


# --- password reset & change (FR-IAM-009) ---------------------------------------------------------------
PASSWORD_RESET_PATH = "/reset-password"


def request_password_reset(identifier: str) -> None:
    """Email a single-use reset link. Silent for unknown, disabled or phone-only accounts: the response
    never reveals whether an account exists (the caller always answers 202)."""
    import secrets

    from yadunex.platform_core.common.mail import send_mail_detached

    user = find_user(identifier)
    if user is None or not user.is_active or not user.email:
        security_event("password_reset_unknown", identifier=_identifier_hash(identifier))
        return
    now = timezone.now()
    # One email per account per cooldown: the per-IP rate limit alone lets many IPs flood one inbox.
    cooldown = timedelta(seconds=_cfg("PASSWORD_RESET_COOLDOWN_SECONDS"))
    if PasswordResetToken.objects.filter(user=user, created_at__gt=now - cooldown).exists():
        security_event("password_reset_cooldown", user=user.id)
        return
    raw = secrets.token_urlsafe(32)
    with transaction.atomic():
        # Only the newest link works.
        PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(used_at=now)
        PasswordResetToken.objects.create(
            user=user,
            token_hash=tokens.hash_token(raw),
            expires_at=now + timedelta(minutes=_cfg("PASSWORD_RESET_TTL_MINUTES")),
        )
        link = f"{settings.YX_PUBLIC_APP_URL}{PASSWORD_RESET_PATH}?token={raw}"
        minutes = _cfg("PASSWORD_RESET_TTL_MINUTES")
        email = user.email
        transaction.on_commit(
            lambda: send_mail_detached(
                subject="Reset your YADUNEX password",
                message=(
                    "Someone asked to reset the password for your YADUNEX account.\n\n"
                    f"Choose a new password: {link}\n\nThis link expires in {minutes} minutes and works once. "
                    "If you did not ask for this, ignore this email; your password is unchanged."
                ),
                from_email=None,
                recipient_list=[email],
            )
        )
    security_event("password_reset_requested", user=user.id)


@transaction.atomic
def reset_password(raw_token: str, new_password: str) -> None:
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError as DjangoValidationError

    now = timezone.now()
    row = (
        PasswordResetToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=tokens.hash_token(raw_token or ""))
        .first()
    )
    if row is None or row.used_at is not None or row.expires_at <= now or not row.user.is_active:
        raise NotFoundError("This reset link is invalid or has expired")
    try:
        validate_password(new_password, row.user)
    except DjangoValidationError as e:
        raise ValidationFailed(
            errors=[{"field": "password", "code": "weak", "message": m} for m in e.messages]
        ) from None
    user = row.user
    user.set_password(new_password)
    user.password_changed_at = now
    user.failed_login_count = 0
    user.locked_until = None
    user.save(update_fields=["password", "password_changed_at", "failed_login_count", "locked_until", "updated_at"])
    row.used_at = now
    row.save(update_fields=["used_at", "updated_at"])
    # Whoever had the old password is signed out everywhere.
    AuthSession.objects.filter(user=user, revoked_at__isnull=True).update(
        revoked_at=now, revoke_reason="password_reset"
    )
    security_event("password_reset_completed", user=user.id)


@transaction.atomic
def change_password(user: User, current_session: AuthSession, current_password: str, new_password: str) -> None:
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError as DjangoValidationError

    if not user.check_password(current_password):
        raise ValidationFailed(
            errors=[{"field": "current_password", "code": "invalid", "message": "Your current password is incorrect."}]
        )
    if current_password == new_password:
        raise ValidationFailed(
            errors=[{"field": "new_password", "code": "unchanged", "message": "Choose a different password."}]
        )
    try:
        validate_password(new_password, user)
    except DjangoValidationError as e:
        raise ValidationFailed(
            errors=[{"field": "new_password", "code": "weak", "message": m} for m in e.messages]
        ) from None
    now = timezone.now()
    user.set_password(new_password)
    user.password_changed_at = now
    user.save(update_fields=["password", "password_changed_at", "updated_at"])
    # Every other device must sign in again with the new password; this one stays signed in.
    AuthSession.objects.filter(user=user, revoked_at__isnull=True).exclude(pk=current_session.pk).update(
        revoked_at=now, revoke_reason="password_changed"
    )
    security_event("password_changed", user=user.id)


PREFERENCE_SCHEMA = {
    "theme": {"light", "dark", "system"},
    "density": {"comfortable", "compact"},
    "sidebar": {"expanded", "collapsed"},
}


def update_preferences(user: User, *, locale: str | None = None, preferences: dict | None = None) -> User:
    errors = []
    if preferences:
        merged = dict(user.preferences or {})
        for key, value in preferences.items():
            allowed = PREFERENCE_SCHEMA.get(key)
            if allowed is None:
                errors.append({"field": f"preferences.{key}", "code": "unknown", "message": "Unknown preference"})
            elif value not in allowed:
                errors.append(
                    {"field": f"preferences.{key}", "code": "invalid", "message": f"One of {sorted(allowed)}"}
                )
            else:
                merged[key] = value
        user.preferences = merged
    if locale is not None:
        if len(locale) > 16:
            errors.append({"field": "locale", "code": "invalid", "message": "Invalid locale"})
        user.preferred_locale = locale
    if errors:
        raise ValidationFailed(errors=errors)
    user.save(update_fields=["preferences", "preferred_locale", "updated_at"])
    return user
