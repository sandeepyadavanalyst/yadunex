from django.db import migrations

from yadunex.platform_core.common.migration_ops import EnableTenantIsolation


class Migration(migrations.Migration):
    dependencies = [("lms", "0001_initial")]
    operations = [EnableTenantIsolation("lmsitem"), EnableTenantIsolation("lmsprogress")]
