from django.apps import AppConfig


class RbacConfig(AppConfig):
    name = "yadunex.platform_core.rbac"
    label = "rbac"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry

        from .manifest import MANIFESTS

        for manifest in MANIFESTS:
            registry.register(manifest)
