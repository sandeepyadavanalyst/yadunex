from django.db import models
from django.db.models import Q

from yadunex.platform_core.common.models import TenantScopedModel


class OrgUnit(TenantScopedModel):
    """Faculty / school / department / division / administrative unit (docs/07 §2). May be institute-wide
    (campus NULL) or belong to one campus. `path` holds ancestor ids for subtree queries and scope checks."""

    class UnitType(models.TextChoices):
        FACULTY = "faculty"
        SCHOOL = "school"
        DEPARTMENT = "department"
        DIVISION = "division"
        ADMIN_UNIT = "admin_unit"

    campus = models.ForeignKey("tenancy.Campus", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    unit_type = models.CharField(max_length=16, choices=UnitType.choices, default=UnitType.DEPARTMENT)
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=255)
    path = models.CharField(max_length=1024, db_index=True)  # "/<root id>/.../<own id>/"
    head_membership = models.ForeignKey(
        "tenancy.Membership", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    status = models.CharField(max_length=16, default="active")

    class Meta(TenantScopedModel.Meta):
        db_table = "department_org_unit"
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="department_org_unit_code_uq"),
            models.CheckConstraint(condition=Q(status__in=["active", "archived"]), name="department_status_ck"),
        ]

    def __str__(self):
        return self.name
