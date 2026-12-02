from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models import Q

from yadunex.platform_core.common.models import BaseModel


class UserManager(BaseUserManager):
    def create_user(self, email=None, phone_e164=None, password=None, **extra):
        if not email and not phone_e164:
            raise ValueError("A user needs an email or a phone number")
        user = self.model(email=email.strip().lower() if email else None, phone_e164=phone_e164 or None, **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user


class User(AbstractBaseUser, BaseModel):
    """Global identity: login credentials only. No tenant personal data lives here (ADR-004)."""

    class Status(models.TextChoices):
        ACTIVE = "active"
        DISABLED = "disabled"

    email = models.EmailField(unique=True, null=True, blank=True)
    phone_e164 = models.CharField(max_length=16, unique=True, null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    failed_login_count = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    preferred_locale = models.CharField(max_length=16, blank=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    #: UI preferences that follow the person across institutes and devices (theme, density…). Not tenant data.
    preferences = models.JSONField(default=dict, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []
    objects = UserManager()

    class Meta:
        db_table = "identity_user"
        constraints = [
            models.CheckConstraint(
                condition=Q(email__isnull=False) | Q(phone_e164__isnull=False), name="identity_user_has_identifier_ck"
            ),
        ]

    @property
    def is_active(self) -> bool:  # used by Django auth internals
        return self.status == self.Status.ACTIVE


class MfaFactor(BaseModel):
    class Type(models.TextChoices):
        TOTP = "totp"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="mfa_factors")
    type = models.CharField(max_length=16, choices=Type.choices)
    secret_encrypted = models.TextField()
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_used_timecode = models.BigIntegerField(default=0)  # prevents TOTP code replay

    class Meta:
        db_table = "identity_mfa_factor"
        constraints = [models.UniqueConstraint(fields=["user", "type"], name="identity_mfa_one_per_type_uq")]


class AuthSession(BaseModel):
    """A login session = one refresh-token family. Revocation takes effect on the next request."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sessions")
    tenant = models.ForeignKey("tenancy.Institute", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    membership_id = models.UUIDField(null=True, blank=True)
    refresh_token_hash = models.CharField(max_length=64, unique=True)
    client_type = models.CharField(max_length=16, default="web")
    device_name = models.CharField(max_length=128, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    amr = models.JSONField(default=list)
    expires_at = models.DateTimeField()
    absolute_expires_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoke_reason = models.CharField(max_length=64, blank=True)

    class Meta:
        db_table = "identity_auth_session"
        indexes = [models.Index(fields=["user", "revoked_at"], name="identity_session_user_idx")]

    @property
    def mfa_satisfied(self) -> bool:
        return "otp" in (self.amr or [])


class RetiredRefreshToken(models.Model):
    """Previously rotated refresh tokens. Presenting one again = token theft → revoke the family."""

    token_hash = models.CharField(max_length=64, primary_key=True)
    session = models.ForeignKey(AuthSession, on_delete=models.CASCADE, related_name="+")
    retired_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "identity_retired_refresh_token"

    def __str__(self):
        return f"retired token for session {self.session_id}"


class LoginEvent(BaseModel):
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    identifier_hash = models.CharField(max_length=64)
    outcome = models.CharField(max_length=32)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)

    class Meta:
        db_table = "identity_login_event"


class PlatformStaff(BaseModel):
    """Platform realm membership (Super Admin, Support, Billing, Auditor). Separate from tenants."""

    class Role(models.TextChoices):
        SUPER_ADMIN = "super_admin"
        SUPPORT = "support"
        BILLING = "billing"
        AUDITOR = "auditor"

    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="platform_staff")
    role = models.CharField(max_length=16, choices=Role.choices)
    status = models.CharField(max_length=16, default="active")

    class Meta:
        db_table = "identity_platform_staff"

    def __str__(self):
        return f"{self.user_id} ({self.role})"


class PasswordResetToken(BaseModel):
    """Single-use, short-lived password reset link. Only the SHA-256 of the token is stored."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "identity_password_reset"
        indexes = [models.Index(fields=["user", "used_at"], name="identity_pwreset_user_idx")]

    def __str__(self):
        return f"password reset for {self.user_id}"
