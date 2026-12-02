from django.db import migrations

from yadunex.platform_core.common.migration_ops import EnableTenantIsolation


class Migration(migrations.Migration):
    dependencies = [("tenancy", "0001_initial")]

    operations = [
        EnableTenantIsolation("campus"),
        EnableTenantIsolation("membership", allow_own_user_rows=True),
        EnableTenantIsolation("personprofile"),
    ]
