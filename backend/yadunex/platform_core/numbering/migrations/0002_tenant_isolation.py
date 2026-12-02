from django.db import migrations

from yadunex.platform_core.common.migration_ops import EnableTenantIsolation


class Migration(migrations.Migration):
    dependencies = [("numbering", "0001_initial"), ("tenancy", "0003_institute_status_hold")]
    operations = [EnableTenantIsolation("numbersequence")]
