from django.core.management.base import BaseCommand

from yadunex.platform_core.modules.catalog_sync import sync_all


class Command(BaseCommand):
    help = "Sync module catalog, permission catalog and role templates from module manifests."

    def handle(self, *args, **options):
        sync_all("owner")
        from yadunex.platform_core.modules.services import sync_module_defaults_all_tenants

        added = sync_module_defaults_all_tenants()
        self.stdout.write(self.style.SUCCESS(f"Catalog synced; {added} default permission grants added"))
