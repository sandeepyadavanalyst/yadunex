"""Academic structure (docs/07 §2). One model fits schools, colleges and coaching:

Program (Grade band / B.Tech CSE / JEE batch) → ProgramLevel (Grade 5 / Semester 3 / Module A)
AcademicYear → Term
Section = ProgramLevel × AcademicYear × Campus  (10-A / CSE-3-B / JEE-Morning-1)
SubjectOffering = Section × Subject (× Term)  →  TeachingAssignment (who teaches it)
"""

from django.db import models
from django.db.models import F, Q

from yadunex.platform_core.common.models import TenantScopedModel


class AcademicYear(TenantScopedModel):
    class Status(models.TextChoices):
        PLANNED = "planned"
        CURRENT = "current"
        CLOSED = "closed"

    campus = models.ForeignKey("tenancy.Campus", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    label = models.CharField(max_length=32)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PLANNED)

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_academic_year"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "campus", "label"], nulls_distinct=False, name="academics_year_label_uq"
            ),
            models.UniqueConstraint(
                fields=["tenant", "campus"],
                condition=Q(status="current"),
                nulls_distinct=False,
                name="academics_one_current_year_uq",
            ),
            models.CheckConstraint(condition=Q(end_date__gt=F("start_date")), name="academics_year_dates_ck"),
        ]

    def __str__(self):
        return self.label


class Term(TenantScopedModel):
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name="terms")
    name = models.CharField(max_length=64)
    sequence = models.PositiveSmallIntegerField()
    start_date = models.DateField()
    end_date = models.DateField()

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_term"
        constraints = [
            models.UniqueConstraint(fields=["academic_year", "name"], name="academics_term_name_uq"),
            models.UniqueConstraint(fields=["academic_year", "sequence"], name="academics_term_seq_uq"),
            models.CheckConstraint(condition=Q(end_date__gt=F("start_date")), name="academics_term_dates_ck"),
        ]

    def __str__(self):
        return self.name


class Program(TenantScopedModel):
    class ProgramType(models.TextChoices):
        GRADE_BAND = "grade_band"
        DEGREE = "degree"
        DIPLOMA = "diploma"
        CERTIFICATE = "certificate"
        COURSE = "course"
        BATCH = "batch"

    class Structure(models.TextChoices):
        ANNUAL = "annual"
        SEMESTER = "semester"
        TRIMESTER = "trimester"
        MODULAR = "modular"
        ROLLING = "rolling"

    org_unit = models.ForeignKey("department.OrgUnit", on_delete=models.PROTECT, related_name="programs")
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=255)
    program_type = models.CharField(max_length=16, choices=ProgramType.choices)
    structure = models.CharField(max_length=16, choices=Structure.choices, default=Structure.ANNUAL)
    duration_levels = models.PositiveSmallIntegerField()
    total_credits = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    status = models.CharField(max_length=16, default="active")

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_program"
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="academics_program_code_uq")]

    def __str__(self):
        return self.name


class ProgramLevel(TenantScopedModel):
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name="levels")
    sequence = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=64)

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_program_level"
        ordering = ["sequence"]
        constraints = [models.UniqueConstraint(fields=["program", "sequence"], name="academics_level_seq_uq")]

    def __str__(self):
        return self.name


class Subject(TenantScopedModel):
    class SubjectType(models.TextChoices):
        THEORY = "theory"
        LAB = "lab"
        ELECTIVE = "elective"
        ACTIVITY = "activity"

    org_unit = models.ForeignKey(
        "department.OrgUnit", null=True, blank=True, on_delete=models.PROTECT, related_name="subjects"
    )
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=255)
    subject_type = models.CharField(max_length=16, choices=SubjectType.choices, default=SubjectType.THEORY)
    credits = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    status = models.CharField(max_length=16, default="active")

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_subject"
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="academics_subject_code_uq")]

    def __str__(self):
        return self.name


class CurriculumVersion(TenantScopedModel):
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name="curricula")
    label = models.CharField(max_length=64)
    effective_from = models.DateField()
    status = models.CharField(max_length=16, default="active")  # draft | active | retired

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_curriculum_version"
        constraints = [models.UniqueConstraint(fields=["program", "label"], name="academics_curriculum_label_uq")]

    def __str__(self):
        return self.label


class CurriculumSubject(TenantScopedModel):
    curriculum = models.ForeignKey(CurriculumVersion, on_delete=models.CASCADE, related_name="subjects")
    program_level = models.ForeignKey(ProgramLevel, on_delete=models.CASCADE, related_name="+")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="+")
    is_elective = models.BooleanField(default=False)
    elective_group = models.CharField(max_length=32, blank=True)
    weekly_periods = models.PositiveSmallIntegerField(default=0)

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_curriculum_subject"
        constraints = [
            models.UniqueConstraint(
                fields=["curriculum", "program_level", "subject"], name="academics_curriculum_subject_uq"
            )
        ]

    def __str__(self):
        return f"{self.program_level_id}:{self.subject_id}"


class Room(TenantScopedModel):
    class RoomType(models.TextChoices):
        CLASSROOM = "classroom"
        LAB = "lab"
        HALL = "hall"
        LIBRARY = "library"
        OTHER = "other"

    campus = models.ForeignKey("tenancy.Campus", on_delete=models.PROTECT, related_name="+")
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=128)
    capacity = models.PositiveIntegerField(default=0)
    room_type = models.CharField(max_length=16, choices=RoomType.choices, default=RoomType.CLASSROOM)
    status = models.CharField(max_length=16, default="active")

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_room"
        constraints = [models.UniqueConstraint(fields=["tenant", "campus", "code"], name="academics_room_code_uq")]

    def __str__(self):
        return self.code


class Section(TenantScopedModel):
    campus = models.ForeignKey("tenancy.Campus", on_delete=models.PROTECT, related_name="+")
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="sections")
    program_level = models.ForeignKey(ProgramLevel, on_delete=models.PROTECT, related_name="sections")
    name = models.CharField(max_length=64)
    capacity = models.PositiveIntegerField(default=40)
    class_teacher = models.ForeignKey(
        "tenancy.Membership", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    default_room = models.ForeignKey(Room, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=16, default="active")

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_section"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "academic_year", "program_level", "campus", "name"], name="academics_section_uq"
            )
        ]

    def __str__(self):
        return self.name


class SubjectOffering(TenantScopedModel):
    """A subject taught to a section (optionally in one term). `campus` is denormalised for scoping."""

    campus = models.ForeignKey("tenancy.Campus", on_delete=models.PROTECT, related_name="+")
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="offerings")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="offerings")
    term = models.ForeignKey(Term, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    weekly_periods = models.PositiveSmallIntegerField(default=0)

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_subject_offering"
        constraints = [
            models.UniqueConstraint(
                fields=["section", "subject", "term"], nulls_distinct=False, name="academics_offering_uq"
            )
        ]

    def __str__(self):
        return f"{self.section_id}:{self.subject_id}"


class TeachingAssignment(TenantScopedModel):
    class Role(models.TextChoices):
        PRIMARY = "primary"
        ASSISTANT = "assistant"
        LAB = "lab"

    offering = models.ForeignKey(SubjectOffering, on_delete=models.CASCADE, related_name="teaching")
    membership = models.ForeignKey("tenancy.Membership", on_delete=models.PROTECT, related_name="+")
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.PRIMARY)
    valid_from = models.DateTimeField(auto_now_add=True)
    valid_to = models.DateTimeField(null=True, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_teaching_assignment"
        constraints = [
            models.UniqueConstraint(
                fields=["offering", "membership"],
                condition=Q(valid_to__isnull=True),
                name="academics_teaching_active_uq",
            )
        ]

    def __str__(self):
        return f"{self.membership_id}@{self.offering_id}"


class CalendarEvent(TenantScopedModel):
    class EventType(models.TextChoices):
        HOLIDAY = "holiday"
        EXAM = "exam"
        EVENT = "event"
        TERM_BREAK = "term_break"

    campus = models.ForeignKey("tenancy.Campus", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name="events")
    title = models.CharField(max_length=255)
    event_type = models.CharField(max_length=16, choices=EventType.choices)
    start_date = models.DateField()
    end_date = models.DateField()
    description = models.TextField(blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "academics_calendar_event"
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=F("start_date")), name="academics_event_dates_ck")
        ]

    def __str__(self):
        return self.title
