from django.db import models
from django.db.models import Q

from yadunex.platform_core.common.models import TenantScopedModel


class ConfigValue(TenantScopedModel):
    """Versioned, immutable configuration values. Definitions live in module manifests (Setting).

    campus = NULL → institute-level value. A change inserts a new version and flips `is_current`.
    """

    class OverrideMode(models.TextChoices):
        OVERRIDE_ALLOWED = "override_allowed"
        LOCKED = "locked"

    campus = models.ForeignKey("tenancy.Campus", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    key = models.CharField(max_length=160)
    value = models.JSONField()
    override_mode = models.CharField(max_length=16, choices=OverrideMode.choices, default=OverrideMode.OVERRIDE_ALLOWED)
    version = models.PositiveIntegerField()
    is_current = models.BooleanField(default=True)
    change_reason = models.TextField()
    changed_by_id = models.UUIDField(null=True, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "configuration_value"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "campus", "key", "version"],
                nulls_distinct=False,
                name="configuration_value_version_uq",
            ),
            models.UniqueConstraint(
                fields=["tenant", "campus", "key"],
                condition=Q(is_current=True),
                nulls_distinct=False,
                name="configuration_value_current_uq",
            ),
            models.CheckConstraint(condition=~Q(change_reason=""), name="configuration_value_reason_ck"),
        ]
