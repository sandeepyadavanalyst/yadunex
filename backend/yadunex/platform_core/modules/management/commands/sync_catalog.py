from django.core.management.base import BaseCommand

from yadunex.platform_core.modules.catalog_sync import sync_all


class Command(BaseCommand):
    help = "Sync module catalog, permission catalog and role templates from module manifests."

    def handle(self, *args, **options):
        sync_all("owner")
        self.stdout.write(self.style.SUCCESS("Catalog synced"))
