from django.db import models

from yadunex.platform_core.common.models import TenantScopedModel


class AttendanceSession(TenantScopedModel):
    """One register: a section on a date (daily mode), or one subject lesson (period mode, offering set)."""

    section = models.ForeignKey("academics.Section", on_delete=models.PROTECT, related_name="+")
    offering = models.ForeignKey(
        "academics.SubjectOffering", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    date = models.DateField()
    period = models.PositiveSmallIntegerField(default=0)  # 0 = whole day
    taken_by = models.ForeignKey("tenancy.Membership", null=True, on_delete=models.SET_NULL, related_name="+")
    #: Bumped on every change; offline clients send the version they started from to detect conflicts.
    version = models.PositiveIntegerField(default=0)

    class Meta(TenantScopedModel.Meta):
        db_table = "attendance_session"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "section", "date", "period", "offering"],
                nulls_distinct=False,
                name="attendance_session_uq",
            )
        ]
        indexes = [models.Index(fields=["tenant", "section", "date"], name="attendance_session_day_idx")]

    def __str__(self):
        return f"{self.section_id}@{self.date}#{self.period}"


class AttendanceMark(TenantScopedModel):
    class Status(models.TextChoices):
        PRESENT = "present"
        ABSENT = "absent"
        LATE = "late"
        EXCUSED = "excused"

    session = models.ForeignKey(AttendanceSession, on_delete=models.CASCADE, related_name="marks")
    student = models.ForeignKey("students.Student", on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=8, choices=Status.choices)
    note = models.CharField(max_length=200, blank=True)
    marked_by = models.ForeignKey("tenancy.Membership", null=True, on_delete=models.SET_NULL, related_name="+")
    #: The session version at which this mark last changed (conflict detection per student).
    changed_in_version = models.PositiveIntegerField(default=0)

    class Meta(TenantScopedModel.Meta):
        db_table = "attendance_mark"
        constraints = [models.UniqueConstraint(fields=["tenant", "session", "student"], name="attendance_mark_uq")]
        indexes = [models.Index(fields=["tenant", "student"], name="attendance_mark_student_idx")]

    def __str__(self):
        return f"{self.student_id}:{self.status}"


class SyncOp(TenantScopedModel):
    """An operation received from a (possibly offline) client, keyed by the client's own id. Replaying the
    same op returns the stored outcome instead of applying it twice."""

    op_id = models.UUIDField()
    membership = models.ForeignKey("tenancy.Membership", on_delete=models.CASCADE, related_name="+")
    result = models.JSONField()

    class Meta(TenantScopedModel.Meta):
        db_table = "attendance_sync_op"
        constraints = [models.UniqueConstraint(fields=["tenant", "op_id"], name="attendance_sync_op_uq")]

    def __str__(self):
        return str(self.op_id)


class AttendanceAlert(TenantScopedModel):
    """A low-attendance alert, at most one per student per month."""

    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="+")
    period_key = models.CharField(max_length=7)  # YYYY-MM
    percentage = models.DecimalField(max_digits=5, decimal_places=2)
    threshold = models.PositiveSmallIntegerField()
    delivery = models.JSONField(default=dict)

    class Meta(TenantScopedModel.Meta):
        db_table = "attendance_alert"
        constraints = [models.UniqueConstraint(fields=["tenant", "student", "period_key"], name="attendance_alert_uq")]

    def __str__(self):
        return f"{self.student_id}:{self.period_key}"
