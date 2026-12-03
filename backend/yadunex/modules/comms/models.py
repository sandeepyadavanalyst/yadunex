from django.db import models

from yadunex.platform_core.common.models import TenantScopedModel


class Announcement(TenantScopedModel):
    class Scope(models.TextChoices):
        INSTITUTE = "institute"
        CAMPUS = "campus"
        SECTION = "section"

    title = models.CharField(max_length=200)
    body = models.TextField(max_length=5000)
    scope_type = models.CharField(max_length=16, choices=Scope.choices)
    scope_id = models.UUIDField(null=True, blank=True)
    #: Who in the scope: any of students, guardians, staff.
    groups = models.JSONField(default=list)
    channels = models.JSONField(default=list)  # in_app is implied; email / sms / push optional
    sent_by = models.ForeignKey("tenancy.Membership", null=True, on_delete=models.SET_NULL, related_name="+")
    sent_at = models.DateTimeField(null=True, blank=True)
    recipient_count = models.PositiveIntegerField(default=0)
    delivery = models.JSONField(default=dict)
    attachment = models.ForeignKey(
        "files.StoredFile", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta(TenantScopedModel.Meta):
        db_table = "comms_announcement"
        indexes = [models.Index(fields=["tenant", "-sent_at"], name="comms_announcement_sent_idx")]

    def __str__(self):
        return self.title


class AnnouncementRecipient(TenantScopedModel):
    """In-app inbox row: who received it (people with a login) and when they read it."""

    announcement = models.ForeignKey(Announcement, on_delete=models.CASCADE, related_name="recipients")
    membership = models.ForeignKey("tenancy.Membership", on_delete=models.CASCADE, related_name="+")
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "comms_announcement_recipient"
        constraints = [
            models.UniqueConstraint(fields=["tenant", "announcement", "membership"], name="comms_recipient_uq")
        ]
        indexes = [models.Index(fields=["tenant", "membership"], name="comms_recipient_member_idx")]

    def __str__(self):
        return f"{self.announcement_id}→{self.membership_id}"
