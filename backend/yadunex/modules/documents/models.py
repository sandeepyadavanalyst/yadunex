from django.db import models

from yadunex.platform_core.common.models import TenantScopedModel


class Document(TenantScopedModel):
    """A published file (circular, policy, syllabus, form) for a scope and an audience."""

    class Scope(models.TextChoices):
        INSTITUTE = "institute"
        CAMPUS = "campus"
        SECTION = "section"

    class Audience(models.TextChoices):
        STAFF = "staff"
        EVERYONE = "everyone"  # staff plus the students and guardians of the scope

    title = models.CharField(max_length=200)
    description = models.CharField(max_length=1000, blank=True)
    category = models.CharField(max_length=64, blank=True)
    file = models.ForeignKey("files.StoredFile", on_delete=models.PROTECT, related_name="+")
    scope_type = models.CharField(max_length=16, choices=Scope.choices)
    scope_id = models.UUIDField(null=True, blank=True)
    audience = models.CharField(max_length=16, choices=Audience.choices, default=Audience.STAFF)
    published_by = models.ForeignKey("tenancy.Membership", null=True, on_delete=models.SET_NULL, related_name="+")
    archived = models.BooleanField(default=False)

    class Meta(TenantScopedModel.Meta):
        db_table = "documents_document"
        indexes = [models.Index(fields=["tenant", "scope_type", "scope_id"], name="documents_scope_idx")]

    def __str__(self):
        return self.title
