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
        from yadunex.platform_core.search.registry import Provider
        from yadunex.platform_core.search.registry import register as register_search

        from . import search

        register_search(Provider("faculty", "faculty", "Faculty", search.search_faculty))
        register_search(Provider("staff", "staff", "Staff", search.search_staff))
