from django.db import migrations

from yadunex.platform_core.common.migration_ops import EnableTenantIsolation


class Migration(migrations.Migration):
    dependencies = [("faculty", "0001_initial"), ("department", "0002_tenant_isolation")]
    operations = [
        EnableTenantIsolation("facultyprofile"),
        EnableTenantIsolation("facultycampusallocation"),
        EnableTenantIsolation("staffprofile"),
    ]
