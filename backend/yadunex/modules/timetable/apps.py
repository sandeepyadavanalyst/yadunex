from django.apps import AppConfig


class TimetableConfig(AppConfig):
    name = "yadunex.modules.timetable"
    label = "timetable"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from yadunex.platform_core.common.modules import registry

        from .manifest import MANIFEST

        registry.register(MANIFEST)
