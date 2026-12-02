from django.db import transaction


def sync_all(using: str = "default") -> None:
    """Sync module catalog, permission catalog and role templates from manifests (idempotent)."""
    from yadunex.platform_core.modules.services import sync_catalog as sync_modules
    from yadunex.platform_core.rbac.services import sync_catalog as sync_rbac

    with transaction.atomic(using=using):
        sync_modules(using)
        sync_rbac(using)


def on_post_migrate(sender, using, **kwargs):
    if sender.label == "modules":
        sync_all(using)
