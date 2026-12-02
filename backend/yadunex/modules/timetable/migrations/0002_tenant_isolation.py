from django.db import migrations

from yadunex.platform_core.common.migration_ops import EnableTenantIsolation


class Migration(migrations.Migration):
    dependencies = [("timetable", "0001_initial"), ("academics", "0003_tenant_isolation")]

    operations = [
        EnableTenantIsolation("periodtemplate"),
        EnableTenantIsolation("perioddefinition"),
        EnableTenantIsolation("timetableversion"),
        EnableTenantIsolation("timetableslot"),
    ]
