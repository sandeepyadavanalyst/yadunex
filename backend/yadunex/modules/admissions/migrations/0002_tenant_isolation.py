from django.db import migrations

from yadunex.platform_core.common.migration_ops import EnableTenantIsolation


class Migration(migrations.Migration):
    dependencies = [("admissions", "0001_initial"), ("students", "0002_tenant_isolation")]
    operations = [EnableTenantIsolation("admissioncycle"), EnableTenantIsolation("application")]
