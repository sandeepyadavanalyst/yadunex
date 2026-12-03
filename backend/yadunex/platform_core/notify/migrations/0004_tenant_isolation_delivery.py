from django.db import migrations

from yadunex.platform_core.common.migration_ops import EnableTenantIsolation


class Migration(migrations.Migration):
    dependencies = [("notify", "0003_delivery")]
    operations = [EnableTenantIsolation("devicetoken"), EnableTenantIsolation("delivery")]
