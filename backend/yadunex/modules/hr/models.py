from django.db import models

from yadunex.platform_core.common.models import TenantScopedModel


class LeaveType(TenantScopedModel):
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=100)
    #: Days per leave year; null = not limited (e.g. unpaid leave).
    annual_quota = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    paid = models.BooleanField(default=True)
    requires_attachment = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "hr_leave_type"
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="hr_leave_type_code_uq")]

    def __str__(self):
        return self.name


class LeaveRequest(TenantScopedModel):
    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"
        CANCELLED = "cancelled"

    membership = models.ForeignKey("tenancy.Membership", on_delete=models.PROTECT, related_name="+")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="requests")
    start_date = models.DateField()
    end_date = models.DateField()
    half_day = models.BooleanField(default=False)
    days = models.DecimalField(max_digits=5, decimal_places=1)
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    attachment = models.ForeignKey(
        "files.StoredFile", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_by = models.ForeignKey(
        "tenancy.Membership", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "hr_leave_request"
        indexes = [models.Index(fields=["tenant", "membership", "start_date"], name="hr_leave_member_idx")]
        constraints = [
            models.CheckConstraint(condition=models.Q(end_date__gte=models.F("start_date")), name="hr_leave_dates_ck")
        ]

    def __str__(self):
        return f"{self.membership_id} {self.start_date}–{self.end_date}"


class StaffAttendance(TenantScopedModel):
    class Status(models.TextChoices):
        PRESENT = "present"
        ABSENT = "absent"
        HALF_DAY = "half_day"
        ON_LEAVE = "on_leave"

    membership = models.ForeignKey("tenancy.Membership", on_delete=models.PROTECT, related_name="+")
    date = models.DateField()
    status = models.CharField(max_length=16, choices=Status.choices)
    check_in = models.DateTimeField(null=True, blank=True)
    check_out = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=8, default="self")  # self | admin
    note = models.CharField(max_length=200, blank=True)
    marked_by = models.ForeignKey("tenancy.Membership", null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta(TenantScopedModel.Meta):
        db_table = "hr_staff_attendance"
        constraints = [models.UniqueConstraint(fields=["tenant", "membership", "date"], name="hr_staff_attendance_uq")]

    def __str__(self):
        return f"{self.membership_id}@{self.date}:{self.status}"
