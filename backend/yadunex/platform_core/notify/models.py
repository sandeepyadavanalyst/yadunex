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


class DeviceToken(TenantScopedModel):
    """A push token registered by the mobile app for one member on one device."""

    recipient = models.ForeignKey("tenancy.Membership", on_delete=models.CASCADE, related_name="+")
    platform = models.CharField(max_length=16)  # ios | android | web
    token = models.CharField(max_length=512)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "notify_device_token"
        constraints = [models.UniqueConstraint(fields=["tenant", "token"], name="notify_device_token_uq")]

    def __str__(self):
        return f"{self.platform}:{self.recipient_id}"


class Delivery(TenantScopedModel):
    """One attempt to reach one person on one external channel. Kept for delivery reports and audits."""

    class Channel(models.TextChoices):
        EMAIL = "email"
        SMS = "sms"
        PUSH = "push"

    class Status(models.TextChoices):
        SENT = "sent"
        FAILED = "failed"
        NO_ADDRESS = "no_address"  # the person has no email / phone / device for this channel

    recipient = models.ForeignKey("tenancy.PersonProfile", null=True, on_delete=models.SET_NULL, related_name="+")
    channel = models.CharField(max_length=8, choices=Channel.choices)
    address = models.CharField(max_length=254, blank=True)  # masked in API responses
    status = models.CharField(max_length=16, choices=Status.choices)
    provider = models.CharField(max_length=32, blank=True)
    provider_ref = models.CharField(max_length=128, blank=True)
    error = models.CharField(max_length=300, blank=True)
    kind = models.CharField(max_length=64)
    source_type = models.CharField(max_length=64, blank=True)
    source_id = models.UUIDField(null=True, blank=True)

    class Meta(TenantScopedModel.Meta):
        db_table = "notify_delivery"
        indexes = [models.Index(fields=["tenant", "source_type", "source_id"], name="notify_delivery_src_idx")]

    def __str__(self):
        return f"{self.channel}:{self.status}"
