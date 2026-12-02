from django.db import models
from django.utils import timezone

from yadunex.platform_core.common.models import BaseModel, TenantScopedModel


class AuditLog(TenantScopedModel):
    """Append-only, per-tenant hash-chained audit trail. The app DB role has no UPDATE/DELETE grant."""

    occurred_at = models.DateTimeField(default=timezone.now)
    actor_type = models.CharField(max_length=16, default="user")
    actor_user_id = models.UUIDField(null=True, blank=True)
    actor_membership_id = models.UUIDField(null=True, blank=True)
    impersonator_user_id = models.UUIDField(null=True, blank=True)
    campus_id = models.UUIDField(null=True, blank=True)
    action = models.CharField(max_length=64)
    entity_type = models.CharField(max_length=64)
    entity_id = models.CharField(max_length=64, blank=True)
    changes = models.JSONField(default=dict)
    context = models.JSONField(default=dict)
    request_id = models.CharField(max_length=64, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    prev_hash = models.CharField(max_length=64, blank=True)
    hash = models.CharField(max_length=64)

    class Meta(TenantScopedModel.Meta):
        db_table = "audit_log"
        indexes = [
            models.Index(fields=["tenant", "-occurred_at"], name="audit_log_tenant_time_idx"),
            models.Index(fields=["tenant", "entity_type", "entity_id"], name="audit_log_entity_idx"),
        ]


class PlatformAuditLog(BaseModel):
    """Platform-realm actions (tenant onboarding, suspension, support access). Not tenant-readable."""

    occurred_at = models.DateTimeField(default=timezone.now)
    actor_user_id = models.UUIDField(null=True, blank=True)
    target_tenant_id = models.UUIDField(null=True, blank=True)
    action = models.CharField(max_length=64)
    entity_type = models.CharField(max_length=64)
    entity_id = models.CharField(max_length=64, blank=True)
    changes = models.JSONField(default=dict)
    context = models.JSONField(default=dict)
    request_id = models.CharField(max_length=64, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = "audit_platform_log"
        indexes = [models.Index(fields=["-occurred_at"], name="audit_platform_time_idx")]
