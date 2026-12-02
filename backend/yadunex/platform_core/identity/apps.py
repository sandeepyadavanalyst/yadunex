from django.apps import AppConfig


class IdentityConfig(AppConfig):
    name = "yadunex.platform_core.identity"
    label = "identity"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry

        from .manifest import MANIFESTS

        for manifest in MANIFESTS:
            registry.register(manifest)
