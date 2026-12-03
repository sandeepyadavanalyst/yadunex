"""Housekeeping for the files core (run daily from the scheduler).

- uploads never attached to a record within the grace period are deleted;
- bytes of deleted files are purged from storage.
Runs per tenant inside its own context, so RLS applies as everywhere else.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from yadunex.platform_core.common.context import tenant_context
from yadunex.platform_core.files import storage
from yadunex.platform_core.files.models import StoredFile
from yadunex.platform_core.tenancy.models import Institute


class Command(BaseCommand):
    help = "Delete abandoned uploads and purge bytes of deleted files."

    def add_arguments(self, parser):
        parser.add_argument("--grace-hours", type=int, default=24)

    def handle(self, *args, grace_hours, **options):
        cutoff = timezone.now() - timedelta(hours=grace_hours)
        abandoned = purged = 0
        for inst in Institute.objects.all():
            with tenant_context(inst.id):
                stale = StoredFile.objects.filter(status=StoredFile.Status.ACTIVE, owner_type="", created_at__lt=cutoff)
                abandoned += stale.update(status=StoredFile.Status.DELETED)
                for f in StoredFile.objects.filter(status=StoredFile.Status.DELETED).exclude(scan_status="purged"):
                    storage.backend().delete(f.key)
                    f.scan_status = "purged"
                    f.save(update_fields=["scan_status", "updated_at"])
                    purged += 1
        self.stdout.write(f"abandoned uploads deleted: {abandoned}; files purged: {purged}")
