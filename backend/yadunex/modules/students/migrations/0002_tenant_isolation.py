from django.db import migrations

from yadunex.platform_core.common.migration_ops import EnableTenantIsolation

# Student and Enrollment reference each other, so both (tenant_id, id) keys must exist before either table's
# composite foreign keys are created. EnableTenantIsolation skips constraints that already exist (by name).
PRE_KEYS = """
ALTER TABLE students_student ADD CONSTRAINT students_student_tenant_pk_uq UNIQUE (tenant_id, id);
ALTER TABLE students_enrollment ADD CONSTRAINT students_enrollment_tenant_pk_uq UNIQUE (tenant_id, id);
"""


class Migration(migrations.Migration):
    dependencies = [("students", "0001_initial"), ("academics", "0003_tenant_isolation")]
    operations = [
        migrations.RunSQL(PRE_KEYS, migrations.RunSQL.noop),
        EnableTenantIsolation("student"),
        EnableTenantIsolation("guardian"),
        EnableTenantIsolation("guardianlink"),
        EnableTenantIsolation("enrollment"),
        EnableTenantIsolation("studenttransfer"),
    ]
