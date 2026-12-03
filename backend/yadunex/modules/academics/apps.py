from django.apps import AppConfig


class AcademicsConfig(AppConfig):
    name = "yadunex.modules.academics"
    label = "academics"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry
        from yadunex.platform_core.rbac.scopes import register_scope

        from . import scoping
        from .manifest import MANIFEST

        registry.register(MANIFEST)
        from yadunex.platform_core.search.registry import Provider
        from yadunex.platform_core.search.registry import register as register_search

        from . import search

        register_search(Provider("sections", "academics", "Sections", search.search_sections))
        register_scope("program", scoping.program_target)
        register_scope("section", scoping.section_target)
        register_scope("subject_offering", scoping.offering_target)
