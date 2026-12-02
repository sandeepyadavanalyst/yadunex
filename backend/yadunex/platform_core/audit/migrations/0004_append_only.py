from django.conf import settings
from django.db import migrations


def revoke(apps, schema_editor):
    app_role = settings.DATABASES["default"]["USER"]
    schema_editor.execute(f'REVOKE UPDATE, DELETE, TRUNCATE ON audit_log FROM "{app_role}"')


def regrant(apps, schema_editor):
    app_role = settings.DATABASES["default"]["USER"]
    schema_editor.execute(f'GRANT UPDATE, DELETE ON audit_log TO "{app_role}"')


class Migration(migrations.Migration):
    """FR-AUD-002: the runtime role may only INSERT and SELECT audit rows."""

    dependencies = [("audit", "0003_tenant_isolation")]
    operations = [migrations.RunPython(revoke, regrant)]
