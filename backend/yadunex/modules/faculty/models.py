from django.db import models
from django.db.models import Q

from yadunex.platform_core.common.models import TenantScopedModel


class FacultyProfile(TenantScopedModel):
    membership = models.OneToOneField("tenancy.Membership", on_delete=models.PROTECT, related_name="faculty_profile")
    employee_no = models.CharField(max_length=64)
    primary_org_unit = models.ForeignKey(
        "department.OrgUnit", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    designation = models.CharField(max_length=128, blank=True)
    qualifications = models.JSONField(default=list, blank=True)
    joined_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, default="active")

    class Meta(TenantScopedModel.Meta):
        db_table = "faculty_profile"
        constraints = [models.UniqueConstraint(fields=["tenant", "employee_no"], name="faculty_employee_no_uq")]

    def __str__(self):
        return self.employee_no


class FacultyCampusAllocation(TenantScopedModel):
    faculty = models.ForeignKey(FacultyProfile, on_delete=models.CASCADE, related_name="allocations")
    campus = models.ForeignKey("tenancy.Campus", on_delete=models.PROTECT, related_name="+")
    fte_share = models.DecimalField(max_digits=3, decimal_places=2, default=1)

    class Meta(TenantScopedModel.Meta):
        db_table = "faculty_campus_allocation"
        constraints = [
            models.UniqueConstraint(fields=["faculty", "campus"], name="faculty_allocation_uq"),
            models.CheckConstraint(condition=Q(fte_share__gt=0) & Q(fte_share__lte=1), name="faculty_fte_ck"),
        ]

    def __str__(self):
        return f"{self.faculty_id}@{self.campus_id}"


class StaffProfile(TenantScopedModel):
    membership = models.OneToOneField("tenancy.Membership", on_delete=models.PROTECT, related_name="staff_profile")
    employee_no = models.CharField(max_length=64)
    org_unit = models.ForeignKey(
        "department.OrgUnit", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    campus = models.ForeignKey("tenancy.Campus", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    designation = models.CharField(max_length=128, blank=True)
    reports_to = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    joined_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, default="active")

    class Meta(TenantScopedModel.Meta):
        db_table = "staff_profile"
        constraints = [models.UniqueConstraint(fields=["tenant", "employee_no"], name="staff_employee_no_uq")]

    def __str__(self):
        return self.employee_no
