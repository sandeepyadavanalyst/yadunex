"""Students, guardians and enrollment history (docs/07 §3).

Personal data lives in the tenant-owned PersonProfile (ADR-004). A student may exist without a login; a login is
a Membership added later (student role, `self` scope). Guardians are shared between siblings.
"""

from django.db import models
from django.db.models import Q

from yadunex.platform_core.common.models import TenantScopedModel


class Student(TenantScopedModel):
    class Status(models.TextChoices):
        ACTIVE = "active"
        SUSPENDED = "suspended"
        WITHDRAWN = "withdrawn"
        GRADUATED = "graduated"
        TRANSFERRED_OUT = "transferred_out"

    INACTIVE = ("withdrawn", "graduated", "transferred_out")

    person_profile = models.OneToOneField("tenancy.PersonProfile", on_delete=models.PROTECT, related_name="student")
    membership = models.ForeignKey(
        "tenancy.Membership", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    home_campus = models.ForeignKey("tenancy.Campus", on_delete=models.PROTECT, related_name="+")
    admission_no = models.CharField(max_length=64)
    admission_date = models.DateField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    # Denormalised pointer to the active enrollment: keeps authorization lookups single-valued and exact.
    current_enrollment = models.ForeignKey(
        "students.Enrollment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    custom_fields = models.JSONField(default=dict, blank=True)
    status_reason = models.TextField(blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "students_student"
        constraints = [models.UniqueConstraint(fields=["tenant", "admission_no"], name="students_admission_no_uq")]

    def __str__(self):
        return self.admission_no


class Guardian(TenantScopedModel):
    person_profile = models.OneToOneField("tenancy.PersonProfile", on_delete=models.PROTECT, related_name="guardian")
    membership = models.ForeignKey(
        "tenancy.Membership", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    occupation = models.CharField(max_length=128, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "students_guardian"

    def __str__(self):
        return str(self.person_profile_id)


class GuardianLink(TenantScopedModel):
    class Relationship(models.TextChoices):
        MOTHER = "mother"
        FATHER = "father"
        LEGAL_GUARDIAN = "legal_guardian"
        GRANDPARENT = "grandparent"
        SIBLING = "sibling"
        OTHER = "other"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="guardian_links")
    guardian = models.ForeignKey(Guardian, on_delete=models.CASCADE, related_name="links")
    relationship = models.CharField(max_length=16, choices=Relationship.choices)
    is_primary = models.BooleanField(default=False)
    can_pay_fees = models.BooleanField(default=True)
    can_view_results = models.BooleanField(default=True)
    can_pickup = models.BooleanField(default=True)
    receives_notifications = models.BooleanField(default=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "students_guardian_link"
        constraints = [
            models.UniqueConstraint(fields=["student", "guardian"], name="students_guardian_link_uq"),
            models.UniqueConstraint(
                fields=["student"], condition=Q(is_primary=True), name="students_one_primary_guardian_uq"
            ),
        ]

    def __str__(self):
        return f"{self.guardian_id}->{self.student_id}"


class Enrollment(TenantScopedModel):
    class Status(models.TextChoices):
        ACTIVE = "active"
        PROMOTED = "promoted"
        COMPLETED = "completed"
        DETAINED = "detained"
        TRANSFERRED = "transferred"
        WITHDRAWN = "withdrawn"

    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="enrollments")
    campus = models.ForeignKey("tenancy.Campus", on_delete=models.PROTECT, related_name="+")
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, related_name="+")
    section = models.ForeignKey("academics.Section", on_delete=models.PROTECT, related_name="enrollments")
    roll_no = models.CharField(max_length=16, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    previous = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta(TenantScopedModel.Meta):
        db_table = "students_enrollment"
        constraints = [
            models.UniqueConstraint(
                fields=["student", "academic_year"],
                condition=Q(status="active"),
                name="students_one_active_enrollment_uq",
            ),
        ]

    def __str__(self):
        return f"{self.student_id}@{self.section_id}"


class StudentTransfer(TenantScopedModel):
    class Status(models.TextChoices):
        REQUESTED = "requested"
        COMPLETED = "completed"
        REJECTED = "rejected"

    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="transfers")
    from_enrollment = models.ForeignKey(Enrollment, on_delete=models.PROTECT, related_name="+")
    to_section = models.ForeignKey("academics.Section", on_delete=models.PROTECT, related_name="+")
    to_enrollment = models.ForeignKey(Enrollment, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.REQUESTED)
    reason = models.TextField()
    requested_by_id = models.UUIDField(null=True, blank=True)
    decided_by_id = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "students_transfer"
        constraints = [
            models.UniqueConstraint(
                fields=["student"], condition=Q(status="requested"), name="students_one_open_transfer_uq"
            ),
        ]

    def __str__(self):
        return f"{self.student_id}:{self.status}"
