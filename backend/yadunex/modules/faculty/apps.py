from django.apps import AppConfig


class FacultyConfig(AppConfig):
    """Faculty and staff records (catalog modules `faculty` and `staff`)."""

    name = "yadunex.modules.faculty"
    label = "faculty"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry

        from .manifest import MANIFESTS

        for m in MANIFESTS:
            registry.register(m)
