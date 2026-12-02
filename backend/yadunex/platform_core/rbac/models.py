from django.db import models
from django.db.models import Q

from yadunex.platform_core.common.models import BaseModel, TenantScopedModel

SCOPE_TYPES = ("institute", "campus", "org_unit", "program", "section", "subject_offering", "self", "linked")
UNSCOPED = ("institute", "self", "linked")


class Permission(models.Model):
    """Platform permission catalog, synced from module manifests (never edited by tenants)."""

    code = models.CharField(max_length=160, primary_key=True)
    module_code = models.CharField(max_length=64)
    realm = models.CharField(max_length=8, default="tenant")
    description = models.TextField(blank=True)
    sensitive = models.BooleanField(default=False)
    system_critical = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "rbac_permission"
        constraints = [
            models.CheckConstraint(condition=Q(realm__in=["tenant", "platform"]), name="rbac_permission_realm_ck")
        ]

    def __str__(self):
        return self.code


class RoleTemplate(BaseModel):
    """Platform-defined starting point for tenant roles (docs/05 §3)."""

    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=128)
    description = models.TextField(blank=True)
    default_scope_type = models.CharField(max_length=24, default="institute")
    permissions = models.JSONField(default=list)  # [{"code": "...", "effect": "allow"}]
    is_default = models.BooleanField(default=True)
    is_locked = models.BooleanField(default=False)
    segment = models.CharField(max_length=16, default="all")
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "rbac_role_template"


class Role(TenantScopedModel):
    template = models.ForeignKey(RoleTemplate, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    code = models.CharField(max_length=64)
    name = models.CharField(max_length=128)
    description = models.TextField(blank=True)
    default_scope_type = models.CharField(max_length=24, default="institute")
    is_locked = models.BooleanField(default=False)  # e.g. Institute Admin: prevents tenant self-lockout
    status = models.CharField(max_length=16, default="active")
    version = models.PositiveIntegerField(default=1)

    class Meta(TenantScopedModel.Meta):
        db_table = "rbac_role"
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="rbac_role_code_uq")]


class RolePermission(TenantScopedModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="grants")
    permission_code = models.CharField(max_length=160)  # may contain '*' segments
    effect = models.CharField(max_length=8, default="allow")

    class Meta(TenantScopedModel.Meta):
        db_table = "rbac_role_permission"
        constraints = [
            models.UniqueConstraint(fields=["role", "permission_code"], name="rbac_role_permission_uq"),
            models.CheckConstraint(condition=Q(effect__in=["allow", "deny"]), name="rbac_role_permission_effect_ck"),
        ]


class RoleAssignment(TenantScopedModel):
    membership = models.ForeignKey("tenancy.Membership", on_delete=models.CASCADE, related_name="assignments")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="assignments")
    scope_type = models.CharField(max_length=24, default="institute")
    scope_id = models.UUIDField(null=True, blank=True)
    source = models.CharField(max_length=16, default="manual")  # manual | derived
    valid_from = models.DateTimeField(auto_now_add=True)
    valid_to = models.DateTimeField(null=True, blank=True)
    assigned_by_id = models.UUIDField(null=True, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "rbac_role_assignment"
        indexes = [models.Index(fields=["tenant", "membership"], name="rbac_assignment_member_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(scope_type__in=SCOPE_TYPES), name="rbac_assignment_scope_type_ck"),
            models.CheckConstraint(
                condition=(Q(scope_type__in=UNSCOPED) & Q(scope_id__isnull=True))
                | (~Q(scope_type__in=UNSCOPED) & Q(scope_id__isnull=False)),
                name="rbac_assignment_scope_id_ck",
            ),
        ]


class UserPermissionOverride(TenantScopedModel):
    membership = models.ForeignKey("tenancy.Membership", on_delete=models.CASCADE, related_name="overrides")
    permission_code = models.CharField(max_length=160)
    effect = models.CharField(max_length=8)
    scope_type = models.CharField(max_length=24, default="institute")
    scope_id = models.UUIDField(null=True, blank=True)
    reason = models.TextField()
    expires_at = models.DateTimeField(null=True, blank=True)
    created_by_id = models.UUIDField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "rbac_user_permission_override"
        constraints = [
            models.CheckConstraint(condition=Q(effect__in=["allow", "deny"]), name="rbac_override_effect_ck"),
            models.CheckConstraint(condition=~Q(reason=""), name="rbac_override_reason_ck"),
        ]
