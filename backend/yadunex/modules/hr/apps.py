from django.apps import AppConfig


class HrConfig(AppConfig):
    """Two catalog modules in one app: Leave Management (`leave`) and Faculty & Staff Attendance (`hr_attendance`)."""

    name = "yadunex.modules.hr"
    label = "hr"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry

        from .manifest import MANIFESTS

        for m in MANIFESTS:
            registry.register(m)
        from yadunex.platform_core.files.registry import register_reader

        from .api import can_read_leave_attachment

        register_reader("hr.leave_request", can_read_leave_attachment)
