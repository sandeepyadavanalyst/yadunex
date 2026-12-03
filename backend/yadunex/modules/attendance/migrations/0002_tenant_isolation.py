from django.db import migrations

from yadunex.platform_core.common.migration_ops import EnableTenantIsolation


class Migration(migrations.Migration):
    dependencies = [("attendance", "0001_initial")]
    operations = [
        EnableTenantIsolation("attendancesession"),
        EnableTenantIsolation("attendancemark"),
        EnableTenantIsolation("syncop"),
        EnableTenantIsolation("attendancealert"),
    ]
