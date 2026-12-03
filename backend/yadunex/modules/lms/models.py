from django.db import models

from yadunex.platform_core.common.models import TenantScopedModel


class LmsItem(TenantScopedModel):
    """One piece of course content for a subject offering (a section's subject)."""

    class Kind(models.TextChoices):
        TEXT = "text"
        LINK = "link"
        FILE = "file"

    offering = models.ForeignKey("academics.SubjectOffering", on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=8, choices=Kind.choices)
    body = models.TextField(max_length=20000, blank=True)
    url = models.URLField(max_length=500, blank=True)
    file = models.ForeignKey("files.StoredFile", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    position = models.PositiveIntegerField(default=0)
    published = models.BooleanField(default=False)
    created_by = models.ForeignKey("tenancy.Membership", null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta(TenantScopedModel.Meta):
        db_table = "lms_item"
        indexes = [models.Index(fields=["tenant", "offering", "position"], name="lms_item_order_idx")]

    def __str__(self):
        return self.title


class LmsProgress(TenantScopedModel):
    item = models.ForeignKey(LmsItem, on_delete=models.CASCADE, related_name="progress")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="+")
    completed_at = models.DateTimeField()

    class Meta(TenantScopedModel.Meta):
        db_table = "lms_progress"
        constraints = [models.UniqueConstraint(fields=["tenant", "item", "student"], name="lms_progress_uq")]

    def __str__(self):
        return f"{self.student_id}✓{self.item_id}"
