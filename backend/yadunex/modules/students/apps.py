from django.apps import AppConfig


class StudentsConfig(AppConfig):
    name = "yadunex.modules.students"
    label = "students"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry
        from yadunex.platform_core.rbac.scopes import register_relational_scope, register_scope

        from . import scoping
        from .manifest import MANIFEST

        registry.register(MANIFEST)
        from yadunex.platform_core.search.registry import Provider
        from yadunex.platform_core.search.registry import register as register_search

        from . import search

        register_search(Provider("students", "students", "Students", search.search_students))
        register_scope("student", scoping.student_scope_target)
        register_relational_scope("self", scoping.expand_self)
        register_relational_scope("linked", scoping.expand_linked)
