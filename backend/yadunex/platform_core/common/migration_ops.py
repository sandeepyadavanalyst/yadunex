"""Migration operations that make tenant isolation part of the schema itself (ADR-002)."""

import hashlib

from django.db.migrations.operations.base import Operation

TENANT_PREDICATE = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
USER_PREDICATE = "user_id = NULLIF(current_setting('app.user_id', true), '')::uuid"


def _constraint_name(table: str, suffix: str) -> str:
    name = f"{table}_{suffix}"
    if len(name) <= 63:
        return name
    digest = hashlib.sha1(name.encode()).hexdigest()[:8]  # noqa: S324 - naming only
    return f"{name[:50]}_{digest}"


def is_tenant_model(model) -> bool:
    return any(f.name == "tenant" and f.is_relation for f in model._meta.concrete_fields) and (
        model._meta.label_lower != "tenancy.institute"
    )


def tenant_isolation_sql(model, using_predicate: str | None = None) -> list[str]:
    table = model._meta.db_table
    using_predicate = using_predicate or TENANT_PREDICATE
    uq = _constraint_name(table, "tenant_pk_uq")
    stmts = [
        f"""DO $$ BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = '{uq}') THEN
                ALTER TABLE "{table}" ADD CONSTRAINT "{uq}" UNIQUE (tenant_id, id);
              END IF; END $$;""",
        f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY;',
        f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY;',
        f'DROP POLICY IF EXISTS tenant_isolation ON "{table}";',
        f'CREATE POLICY tenant_isolation ON "{table}" USING ({using_predicate}) WITH CHECK ({TENANT_PREDICATE});',
    ]
    for field in model._meta.concrete_fields:
        if not field.is_relation or field.name == "tenant" or not field.many_to_one:
            continue
        parent = field.related_model
        if not is_tenant_model(parent):
            continue
        fk = _constraint_name(table, f"{field.column}_tfk")
        stmts.append(
            f"""DO $$ BEGIN
                  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = '{fk}') THEN
                    ALTER TABLE "{table}" ADD CONSTRAINT "{fk}" FOREIGN KEY (tenant_id, "{field.column}")
                      REFERENCES "{parent._meta.db_table}" (tenant_id, id) DEFERRABLE INITIALLY DEFERRED;
                  END IF; END $$;"""
        )
    return stmts


class EnableTenantIsolation(Operation):
    """Enable + FORCE row-level security, add UNIQUE(tenant_id, id) and composite tenant foreign keys.

    Idempotent: re-run it in a later migration after adding new foreign keys to a tenant model.
    `allow_own_user_rows=True` additionally lets a user see their own rows across tenants (used only
    for memberships, so a user can list the institutes they belong to before choosing one).
    """

    reversible = True

    def __init__(self, model_name: str, allow_own_user_rows: bool = False):
        self.model_name = model_name
        self.allow_own_user_rows = allow_own_user_rows

    def state_forwards(self, app_label, state):
        pass

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        model = to_state.apps.get_model(app_label, self.model_name)
        predicate = f"({TENANT_PREDICATE}) OR ({USER_PREDICATE})" if self.allow_own_user_rows else None
        for stmt in tenant_isolation_sql(model, predicate):
            schema_editor.execute(stmt)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        model = from_state.apps.get_model(app_label, self.model_name)
        table = model._meta.db_table
        schema_editor.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{table}";')
        schema_editor.execute(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY;')
        schema_editor.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY;')

    def describe(self):
        return f"Enable tenant isolation (RLS + composite FKs) on {self.model_name}"

    def deconstruct(self):
        kwargs = {"model_name": self.model_name}
        if self.allow_own_user_rows:
            kwargs["allow_own_user_rows"] = True
        return (self.__class__.__qualname__, [], kwargs)
