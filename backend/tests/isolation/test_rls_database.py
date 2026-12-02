"""Database-layer isolation (docs/03 §5, L5/L6; testing strategy §4.4). These tests talk to PostgreSQL
directly as the runtime role, bypassing the ORM managers, to prove RLS holds on its own."""

import pytest
from django.apps import apps
from django.db import IntegrityError, ProgrammingError, connection, transaction

from yadunex.platform_core.common.context import set_db_context, tenant_context
from yadunex.platform_core.common.migration_ops import is_tenant_model
from yadunex.platform_core.common.models import TenantScopedModel

pytestmark = pytest.mark.django_db

TENANT_MODELS = [m for m in apps.get_models() if issubclass(m, TenantScopedModel)]


def test_every_tenant_model_is_detected():
    assert len(TENANT_MODELS) >= 10
    assert all(is_tenant_model(m) for m in TENANT_MODELS)


@pytest.mark.req("FR-TEN-002")
@pytest.mark.parametrize("model", TENANT_MODELS, ids=lambda m: m._meta.db_table)
def test_rls_enabled_forced_and_policy_present(model):
    table = model._meta.db_table
    with connection.cursor() as cur:
        cur.execute("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = %s", [table])
        enabled, forced = cur.fetchone()
        cur.execute(
            "SELECT count(*) FROM pg_policies WHERE tablename = %s AND policyname = 'tenant_isolation'", [table]
        )
        (policies,) = cur.fetchone()
    assert enabled and forced, f"{table}: RLS must be ENABLED and FORCED"
    assert policies == 1, f"{table}: missing tenant_isolation policy"


@pytest.mark.req("FR-TEN-003")
@pytest.mark.parametrize("model", TENANT_MODELS, ids=lambda m: m._meta.db_table)
def test_composite_tenant_foreign_keys(model):
    """Every FK from a tenant table to another tenant table must include tenant_id."""
    table = model._meta.db_table
    with connection.cursor() as cur:
        cur.execute(
            """SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid
               WHERE t.relname = %s AND c.contype IN ('f', 'u')""",
            [table],
        )
        defs = [r[0] for r in cur.fetchall()]
    assert "UNIQUE (tenant_id, id)" in defs, f"{table}: missing UNIQUE (tenant_id, id)"
    for field in model._meta.concrete_fields:
        if field.many_to_one and field.name != "tenant" and is_tenant_model(field.related_model):
            expected = (
                f"FOREIGN KEY (tenant_id, {field.column}) REFERENCES {field.related_model._meta.db_table}"
                f"(tenant_id, id)"
            )
            assert any(d.startswith(expected) for d in defs), f"{table}.{field.column}: composite FK missing"


def test_runtime_role_cannot_bypass_rls():
    with connection.cursor() as cur:
        cur.execute("SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = current_user")
        bypass, superuser = cur.fetchone()
        cur.execute("SELECT count(*) FROM pg_tables WHERE tableowner = current_user")
        (owned,) = cur.fetchone()
    assert not bypass and not superuser
    assert owned == 0, "runtime role must not own tables (owners bypass non-forced RLS)"


def _count(table):
    with connection.cursor() as cur:
        cur.execute(f'SELECT count(*), count(DISTINCT tenant_id) FROM "{table}"')
        return cur.fetchone()


@pytest.mark.req("FR-TEN-002")
@pytest.mark.parametrize(
    "table",
    [
        "tenancy_campus",
        "tenancy_person_profile",
        "rbac_role",
        "rbac_role_permission",
        "rbac_role_assignment",
        "audit_log",
    ],
)
def test_raw_sql_sees_nothing_without_context_and_only_own_tenant_with_it(world, table):
    with transaction.atomic():
        set_db_context(None, None)
        assert _count(table) == (0, 0)
    with transaction.atomic():
        set_db_context(world.a.id, None)
        rows, tenants = _count(table)
        assert rows > 0 and tenants == 1
        with connection.cursor() as cur:
            cur.execute(f'SELECT count(*) FROM "{table}" WHERE tenant_id = %s', [world.b.id])
            assert cur.fetchone()[0] == 0


def test_membership_policy_exposes_only_own_rows_across_tenants(world):
    with transaction.atomic():
        set_db_context(None, world.shared.id)
        with connection.cursor() as cur:
            cur.execute("SELECT DISTINCT user_id FROM tenancy_membership")
            assert {r[0] for r in cur.fetchall()} == {world.shared.id}
            cur.execute("SELECT count(DISTINCT tenant_id) FROM tenancy_membership")
            assert cur.fetchone()[0] == 2


def test_insert_for_another_tenant_is_rejected_by_with_check(world):
    with pytest.raises(ProgrammingError, match="row-level security"), transaction.atomic():
        set_db_context(world.a.id, None)
        with connection.cursor() as cur:
            cur.execute(
                "INSERT INTO tenancy_campus (id, tenant_id, code, name, address, timezone, contact_email,"
                " contact_phone, status, is_head_campus, version, created_at, updated_at) VALUES"
                " (gen_random_uuid(), %s, 'X', 'X', '{}', '', '', '', 'active', false, 1, now(), now())",
                [world.b.id],
            )


def test_update_cannot_move_rows_to_another_tenant(world):
    with pytest.raises(ProgrammingError, match="row-level security"), transaction.atomic():
        set_db_context(world.a.id, None)
        with connection.cursor() as cur:
            cur.execute("UPDATE tenancy_campus SET tenant_id = %s", [world.b.id])


def test_composite_fk_blocks_cross_tenant_reference_even_if_app_logic_fails(world):
    """Even with RLS satisfied for the child row, a parent id from another tenant cannot be referenced."""
    from yadunex.platform_core.rbac.models import Role, RoleAssignment
    from yadunex.platform_core.tenancy.models import Membership

    with tenant_context(world.b.id):
        b_role_id = Role.objects.get(code="director").id
    with pytest.raises(IntegrityError), tenant_context(world.a.id):
        m = Membership.objects.filter(user=world.a_admin).first()
        RoleAssignment.unscoped.create(tenant_id=world.a.id, membership=m, role_id=b_role_id, scope_type="institute")
        connection.check_constraints()


def test_audit_log_is_append_only_for_runtime_role(world):
    with pytest.raises(ProgrammingError, match="permission denied"), tenant_context(world.a.id):
        with connection.cursor() as cur:
            cur.execute("UPDATE audit_log SET action = 'tampered'")
    with pytest.raises(ProgrammingError, match="permission denied"), tenant_context(world.a.id):
        with connection.cursor() as cur:
            cur.execute("DELETE FROM audit_log")


def test_orm_refuses_tenant_queries_without_context(db):
    from yadunex.platform_core.common.context import TenantContextMissing
    from yadunex.platform_core.tenancy.models import Campus

    with pytest.raises(TenantContextMissing):
        list(Campus.objects.all())


def test_orm_refuses_cross_tenant_save(world):
    from yadunex.platform_core.common.models import CrossTenantWrite
    from yadunex.platform_core.tenancy.models import Campus

    with tenant_context(world.a.id):
        campus = Campus.objects.first()
    with pytest.raises(CrossTenantWrite), tenant_context(world.b.id):
        campus.name = "hijacked"
        campus.save()
