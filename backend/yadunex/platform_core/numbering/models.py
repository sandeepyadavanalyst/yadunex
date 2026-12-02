from django.db import models

from yadunex.platform_core.common.models import TenantScopedModel


class NumberSequence(TenantScopedModel):
    """Counter per tenant / campus / code / period. Allocation row-locks it inside the caller's transaction, so
    numbers are gap-free for committed records and never duplicated under concurrency (docs/08 §3)."""

    campus = models.ForeignKey("tenancy.Campus", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    code = models.CharField(max_length=64)
    period_key = models.CharField(max_length=16)
    next_value = models.PositiveBigIntegerField(default=1)

    class Meta(TenantScopedModel.Meta):
        db_table = "numbering_sequence"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "campus", "code", "period_key"], nulls_distinct=False, name="numbering_sequence_uq"
            ),
        ]

    def __str__(self):
        return f"{self.code}:{self.period_key}={self.next_value}"
