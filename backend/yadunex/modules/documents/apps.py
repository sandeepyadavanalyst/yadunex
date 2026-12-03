from django.apps import AppConfig


class DocumentsConfig(AppConfig):
    name = "yadunex.modules.documents"
    label = "documents"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry
        from yadunex.platform_core.files.registry import register_reader

        from .api import can_read_file
        from .manifest import MANIFEST

        registry.register(MANIFEST)
        register_reader("documents.document", can_read_file)
