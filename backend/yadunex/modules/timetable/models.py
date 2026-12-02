from django.db import models
from django.db.models import F, Q

from yadunex.platform_core.common.models import TenantScopedModel


class PeriodTemplate(TenantScopedModel):
    """The daily bell schedule of a campus (e.g. 8 periods + 2 breaks)."""

    campus = models.ForeignKey("tenancy.Campus", on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=64)
    working_days = models.JSONField(default=list)  # ISO weekdays, e.g. [1,2,3,4,5,6]

    class Meta(TenantScopedModel.Meta):
        db_table = "timetable_period_template"
        constraints = [models.UniqueConstraint(fields=["tenant", "campus", "name"], name="timetable_template_uq")]

    def __str__(self):
        return self.name


class PeriodDefinition(TenantScopedModel):
    template = models.ForeignKey(PeriodTemplate, on_delete=models.CASCADE, related_name="periods")
    sequence = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=32)
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_break = models.BooleanField(default=False)

    class Meta(TenantScopedModel.Meta):
        db_table = "timetable_period"
        ordering = ["sequence"]
        constraints = [
            models.UniqueConstraint(fields=["template", "sequence"], name="timetable_period_seq_uq"),
            models.CheckConstraint(condition=Q(end_time__gt=F("start_time")), name="timetable_period_times_ck"),
        ]

    def __str__(self):
        return self.name


class TimetableVersion(TenantScopedModel):
    class Status(models.TextChoices):
        DRAFT = "draft"
        PUBLISHED = "published"
        SUPERSEDED = "superseded"

    campus = models.ForeignKey("tenancy.Campus", on_delete=models.PROTECT, related_name="+")
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, related_name="+")
    term = models.ForeignKey("academics.Term", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    period_template = models.ForeignKey(PeriodTemplate, on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=128)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    effective_from = models.DateField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "timetable_version"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "campus", "academic_year", "term"],
                nulls_distinct=False,
                condition=Q(status="published"),
                name="timetable_one_published_uq",
            ),
        ]

    def __str__(self):
        return self.name


class TimetableSlot(TenantScopedModel):
    """One lesson. The database itself refuses section, teacher and room double-booking within a version."""

    version = models.ForeignKey(TimetableVersion, on_delete=models.CASCADE, related_name="slots")
    day_of_week = models.PositiveSmallIntegerField()  # ISO 1=Mon … 7=Sun
    period = models.ForeignKey(PeriodDefinition, on_delete=models.PROTECT, related_name="+")
    section = models.ForeignKey("academics.Section", on_delete=models.CASCADE, related_name="+")
    offering = models.ForeignKey("academics.SubjectOffering", on_delete=models.PROTECT, related_name="+")
    teacher = models.ForeignKey("tenancy.Membership", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    room = models.ForeignKey("academics.Room", null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta(TenantScopedModel.Meta):
        db_table = "timetable_slot"
        constraints = [
            models.CheckConstraint(condition=Q(day_of_week__gte=1) & Q(day_of_week__lte=7), name="timetable_day_ck"),
            models.UniqueConstraint(
                fields=["version", "day_of_week", "period", "section"], name="timetable_section_clash_uq"
            ),
            models.UniqueConstraint(
                fields=["version", "day_of_week", "period", "teacher"],
                condition=Q(teacher__isnull=False),
                name="timetable_teacher_clash_uq",
            ),
            models.UniqueConstraint(
                fields=["version", "day_of_week", "period", "room"],
                condition=Q(room__isnull=False),
                name="timetable_room_clash_uq",
            ),
        ]

    def __str__(self):
        return f"{self.day_of_week}/{self.period_id}/{self.section_id}"
