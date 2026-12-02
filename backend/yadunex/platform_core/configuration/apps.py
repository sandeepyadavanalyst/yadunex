from django.apps import AppConfig


class ConfigurationConfig(AppConfig):
    name = "yadunex.platform_core.configuration"
    label = "configuration"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry

        from .manifest import MANIFESTS

        for manifest in MANIFESTS:
            registry.register(manifest)
