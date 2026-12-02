from django.conf import settings
from django.db import models
from django.db.models import Q

from yadunex.platform_core.common.models import BaseModel, TenantScopedModel


class Organization(BaseModel):
    """Optional commercial grouping of institutes. Owns no tenant data (docs/03 §4)."""

    name = models.CharField(max_length=255)
    legal_name = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=16, default="active")

    class Meta:
        db_table = "tenancy_organization"


class Institute(BaseModel):
    """The tenant. `Institute.id` is the `tenant_id` of every tenant-owned row.

    This registry table is not RLS-protected: it holds no personal data and must be readable to resolve
    hosts and list a user's institutes. Access goes through tenancy services only.
    """

    class Status(models.TextChoices):
        PENDING = "pending"
        TRIALING = "trialing"
        ACTIVE = "active"
        SUSPENDED = "suspended"  # read-only
        DEACTIVATED = "deactivated"  # no login
        ARCHIVED = "archived"

    class Type(models.TextChoices):
        SCHOOL = "school"
        COLLEGE = "college"
        UNIVERSITY = "university"
        COACHING = "coaching"
        TRAINING = "training"
        TECHNICAL = "technical"
        PROFESSIONAL = "professional"
        VOCATIONAL = "vocational"
        OTHER = "other"

    organization = models.ForeignKey(Organization, null=True, blank=True, on_delete=models.PROTECT)
    slug = models.SlugField(max_length=63, unique=True)
    legal_name = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255)
    institute_type = models.CharField(max_length=32, choices=Type.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    status_reason = models.TextField(blank=True)
    # Set when platform staff suspend/deactivate manually; while set, subscription changes do not alter
    # the operational status (docs/06 §5). Cleared on manual activation.
    status_hold = models.CharField(max_length=16, blank=True)
    default_locale = models.CharField(max_length=16, default="en")
    default_timezone = models.CharField(max_length=64, default="UTC")
    default_currency = models.CharField(max_length=3, default="USD")
    branding = models.JSONField(default=dict, blank=True)
    registration_numbers = models.JSONField(default=dict, blank=True)
    onboarding_template = models.CharField(max_length=32, blank=True)
    rbac_version = models.BigIntegerField(default=1)
    config_version = models.BigIntegerField(default=1)
    approved_by_id = models.UUIDField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tenancy_institute"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["pending", "trialing", "active", "suspended", "deactivated", "archived"]),
                name="tenancy_institute_status_ck",
            ),
        ]

    @property
    def read_only(self) -> bool:
        return self.status == self.Status.SUSPENDED

    @property
    def allows_login(self) -> bool:
        return self.status in (self.Status.TRIALING, self.Status.ACTIVE, self.Status.SUSPENDED)

    def __str__(self):
        return self.display_name


class InstituteDomain(BaseModel):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name="domains")
    hostname = models.CharField(max_length=253, unique=True)
    is_primary = models.BooleanField(default=False)
    verification_token = models.CharField(max_length=64, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tenancy_institute_domain"


class Campus(TenantScopedModel):
    class Status(models.TextChoices):
        ACTIVE = "active"
        INACTIVE = "inactive"
        ARCHIVED = "archived"

    code = models.CharField(max_length=32)
    name = models.CharField(max_length=255)
    address = models.JSONField(default=dict, blank=True)
    timezone = models.CharField(max_length=64, blank=True)  # blank = inherit institute
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    is_head_campus = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)

    class Meta(TenantScopedModel.Meta):
        db_table = "tenancy_campus"
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="tenancy_campus_code_uq"),
            models.UniqueConstraint(
                fields=["tenant"], condition=Q(is_head_campus=True), name="tenancy_campus_one_head_uq"
            ),
        ]

    def __str__(self):
        return self.name


class Membership(TenantScopedModel):
    """The ONLY gateway from a global identity into a tenant (docs/03 §4)."""

    class Status(models.TextChoices):
        INVITED = "invited"
        ACTIVE = "active"
        SUSPENDED = "suspended"
        ENDED = "ended"

    class MemberType(models.TextChoices):
        STAFF = "staff"
        FACULTY = "faculty"
        STUDENT = "student"
        GUARDIAN = "guardian"
        APPLICANT = "applicant"
        OTHER = "other"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="memberships"
    )
    member_type = models.CharField(max_length=16, choices=MemberType.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.INVITED)
    primary_campus = models.ForeignKey(Campus, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    invite_email = models.EmailField(blank=True)
    invite_token_hash = models.CharField(max_length=64, null=True, blank=True, unique=True)
    invite_expires_at = models.DateTimeField(null=True, blank=True)
    invited_by_id = models.UUIDField(null=True, blank=True)
    joined_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "tenancy_membership"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "user"], condition=Q(user__isnull=False), name="tenancy_membership_user_uq"
            ),
            models.CheckConstraint(
                condition=Q(status="invited") | Q(user__isnull=False), name="tenancy_membership_active_has_user_ck"
            ),
        ]


class PersonProfile(TenantScopedModel):
    """Personal data as known to ONE institute. Never shared across tenants (ADR-004)."""

    membership = models.OneToOneField(
        Membership, null=True, blank=True, on_delete=models.PROTECT, related_name="profile"
    )
    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    custom_fields = models.JSONField(default=dict, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "tenancy_person_profile"

    @property
    def display_name(self) -> str:
        return " ".join(p for p in (self.first_name, self.last_name) if p)
