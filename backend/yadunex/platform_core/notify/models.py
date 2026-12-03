from django.db import models

from yadunex.platform_core.common.models import TenantScopedModel


class Notification(TenantScopedModel):
    """An in-app notification for ONE member of ONE institute (docs/04 §2: `notify` is an always-on core service).

    Tenant isolation is RLS; per-person isolation is the recipient filter applied on every read and write.
    The text is rendered when the notification is created, so it never needs the source record to display.
    """

    class Level(models.TextChoices):
        INFO = "info"
        ACTION = "action"  # something waits for the recipient (approval, review)
        WARNING = "warning"

    recipient = models.ForeignKey("tenancy.Membership", on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=64)
    level = models.CharField(max_length=16, choices=Level.choices, default=Level.INFO)
    title = models.CharField(max_length=200)
    body = models.CharField(max_length=1000, blank=True)
    link = models.CharField(max_length=300, blank=True)  # app-relative path, validated on create
    source_type = models.CharField(max_length=64, blank=True)
    source_id = models.UUIDField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "notify_notification"
        indexes = [
            models.Index(fields=["tenant", "recipient", "read_at", "-created_at"], name="notify_inbox_idx"),
        ]

    def __str__(self):
        return f"{self.kind} → {self.recipient_id}"
