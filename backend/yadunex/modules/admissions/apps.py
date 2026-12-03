from django.apps import AppConfig


class AdmissionsConfig(AppConfig):
    name = "yadunex.modules.admissions"
    label = "admissions"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry

        from .manifest import MANIFEST

        registry.register(MANIFEST)
        from yadunex.platform_core.search.registry import Provider
        from yadunex.platform_core.search.registry import register as register_search

        from . import search

        register_search(Provider("applications", "admissions", "Applications", search.search_applications))
