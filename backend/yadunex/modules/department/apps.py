from django.apps import AppConfig


class DepartmentConfig(AppConfig):
    name = "yadunex.modules.department"
    label = "department"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry
        from yadunex.platform_core.rbac.scopes import register_scope

        from .manifest import MANIFEST
        from .services import org_unit_target

        registry.register(MANIFEST)
        register_scope("org_unit", org_unit_target)
