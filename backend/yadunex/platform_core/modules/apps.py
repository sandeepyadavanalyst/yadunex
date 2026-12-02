from django.apps import AppConfig


class ModulesConfig(AppConfig):
    name = "yadunex.platform_core.modules"
    label = "modules"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry

        from .manifest import MANIFESTS

        for manifest in MANIFESTS:
            registry.register(manifest)
        # modules is the last core app to load: validate the full dependency graph once.
        registry.validate()

        from django.db.models.signals import post_migrate

        from .catalog_sync import on_post_migrate

        post_migrate.connect(on_post_migrate, sender=self)
