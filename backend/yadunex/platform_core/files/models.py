from django.db import models

from yadunex.platform_core.common.models import TenantScopedModel


class StoredFile(TenantScopedModel):
    """Metadata for one uploaded file. Bytes live in the storage backend under a tenant-prefixed key; the
    database is the only index, so a key is never guessable from a URL and every read goes through an access check.

    Lifecycle: uploaded (unattached, owned by its uploader) → attached to a module record (owner_type/owner_id),
    whose module decides who may read it → deleted (soft; bytes purged by the sweeper).
    """

    class Status(models.TextChoices):
        ACTIVE = "active"
        DELETED = "deleted"

    key = models.CharField(max_length=200, unique=True)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    size = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    purpose = models.CharField(max_length=32)
    uploaded_by = models.ForeignKey("tenancy.Membership", null=True, on_delete=models.SET_NULL, related_name="+")
    owner_type = models.CharField(max_length=64, blank=True)
    owner_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    #: Malware scanning is an integration point (ClamAV / cloud scanner); until one is configured files are
    #: served with attachment disposition and a sandboxing CSP, and active content types are refused at upload.
    scan_status = models.CharField(max_length=16, default="not_scanned")

    class Meta(TenantScopedModel.Meta):
        db_table = "files_stored_file"
        indexes = [models.Index(fields=["tenant", "owner_type", "owner_id"], name="files_owner_idx")]

    def __str__(self):
        return self.original_name
