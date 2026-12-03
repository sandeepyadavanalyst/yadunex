from django.apps import AppConfig


class CommsConfig(AppConfig):
    name = "yadunex.modules.comms"
    label = "comms"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry
        from yadunex.platform_core.files.registry import register_reader

        from .api import can_read_attachment
        from .manifest import MANIFEST

        registry.register(MANIFEST)
        register_reader("comms.announcement", can_read_attachment)
