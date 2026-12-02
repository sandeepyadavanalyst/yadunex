from django.db import migrations

from yadunex.platform_core.common.migration_ops import EnableTenantIsolation


class Migration(migrations.Migration):
    dependencies = [("configuration", "0002_initial"), ("tenancy", "0002_tenant_isolation")]

    operations = [
        EnableTenantIsolation("configvalue"),
    ]
