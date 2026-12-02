from django.db import models
from django.db.models import F, Q

from yadunex.platform_core.common.models import TenantScopedModel


class AdmissionCycle(TenantScopedModel):
    class Status(models.TextChoices):
        DRAFT = "draft"
        OPEN = "open"
        CLOSED = "closed"

    name = models.CharField(max_length=128)
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, related_name="+")
    campus = models.ForeignKey("tenancy.Campus", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    opens_on = models.DateField()
    closes_on = models.DateField()
    program_level_ids = models.JSONField(default=list)  # levels applicants may apply to (validated, same tenant)
    # Extra questions: [{"key": "previous_school", "label": "Previous school", "type": "text", "required": true}]
    form_fields = models.JSONField(default=list, blank=True)
    public = models.BooleanField(default=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "admissions_cycle"
        constraints = [models.CheckConstraint(condition=Q(closes_on__gte=F("opens_on")), name="admissions_dates_ck")]

    def __str__(self):
        return self.name


class Application(TenantScopedModel):
    class Status(models.TextChoices):
        SUBMITTED = "submitted"
        UNDER_REVIEW = "under_review"
        OFFERED = "offered"
        ACCEPTED = "accepted"
        ENROLLED = "enrolled"
        REJECTED = "rejected"
        WITHDRAWN = "withdrawn"

    FINAL = ("enrolled", "rejected", "withdrawn")

    cycle = models.ForeignKey(AdmissionCycle, on_delete=models.PROTECT, related_name="applications")
    campus = models.ForeignKey("tenancy.Campus", on_delete=models.PROTECT, related_name="+")
    program_level = models.ForeignKey("academics.ProgramLevel", on_delete=models.PROTECT, related_name="+")
    application_no = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SUBMITTED)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=16, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    guardians = models.JSONField(default=list)  # [{first_name, last_name, email, phone, relationship}]
    form_data = models.JSONField(default=dict, blank=True)
    source = models.CharField(max_length=16, default="public")  # public | staff
    offered_section = models.ForeignKey(
        "academics.Section", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    student = models.ForeignKey("students.Student", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decision_note = models.TextField(blank=True)
    decided_by_id = models.UUIDField(null=True, blank=True)
    submitted_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "admissions_application"
        constraints = [models.UniqueConstraint(fields=["tenant", "application_no"], name="admissions_app_no_uq")]

    def __str__(self):
        return self.application_no
