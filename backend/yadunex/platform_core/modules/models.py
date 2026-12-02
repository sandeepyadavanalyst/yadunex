from django.db import models
from django.db.models import Q

from yadunex.platform_core.common.models import TenantScopedModel


class PlatformModule(models.Model):
    """Module catalog synced from manifests."""

    code = models.CharField(max_length=64, primary_key=True)
    name = models.CharField(max_length=128)
    tier = models.CharField(max_length=16)
    toggleable = models.BooleanField(default=True)
    implemented = models.BooleanField(default=False)
    depends_on = models.JSONField(default=dict)
    version = models.CharField(max_length=32, default="1.0.0")

    class Meta:
        db_table = "modules_platform_module"

    def __str__(self):
        return self.code


class TenantModule(TenantScopedModel):
    class Status(models.TextChoices):
        ENABLED = "enabled"
        DISABLED = "disabled"
        ENTITLEMENT_SUSPENDED = "entitlement_suspended"

    module_code = models.CharField(max_length=64)
    status = models.CharField(max_length=24, choices=Status.choices)
    status_changed_at = models.DateTimeField(auto_now=True)
    changed_by_id = models.UUIDField(null=True, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "modules_tenant_module"
        constraints = [
            models.UniqueConstraint(fields=["tenant", "module_code"], name="modules_tenant_module_uq"),
            models.CheckConstraint(
                condition=Q(status__in=["enabled", "disabled", "entitlement_suspended"]),
                name="modules_tenant_module_status_ck",
            ),
        ]
