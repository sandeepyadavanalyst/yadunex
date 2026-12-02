from django.db import migrations

from yadunex.platform_core.common.migration_ops import EnableTenantIsolation


class Migration(migrations.Migration):
    dependencies = [("academics", "0002_initial"), ("department", "0002_tenant_isolation")]

    operations = [
        EnableTenantIsolation("academicyear"),
        EnableTenantIsolation("term"),
        EnableTenantIsolation("program"),
        EnableTenantIsolation("programlevel"),
        EnableTenantIsolation("subject"),
        EnableTenantIsolation("curriculumversion"),
        EnableTenantIsolation("curriculumsubject"),
        EnableTenantIsolation("room"),
        EnableTenantIsolation("section"),
        EnableTenantIsolation("subjectoffering"),
        EnableTenantIsolation("teachingassignment"),
        EnableTenantIsolation("calendarevent"),
    ]
