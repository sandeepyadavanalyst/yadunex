"""API-layer cross-tenant isolation harness (testing strategy §4).

Tenant A's Institute Admin holds EVERY permission in A (wildcard role). They then attack tenant B's
resources by id, by list, by command endpoints, by injecting tenant ids and by using B's ids as
foreign keys. Every attempt must fail as "not found" / validation error — never leak, never write.

`test_every_tenant_endpoint_is_covered` fails the build when a new tenant endpoint is added without
an entry in COVERAGE.
"""

import pytest

from tests.conftest import client_for
from yadunex.platform_core.common.context import tenant_context

pytestmark = pytest.mark.django_db


def b_objects(world) -> dict:
    """One object of every tenant-scoped resource type, owned by tenant B."""
    from yadunex.platform_core.audit.models import AuditLog
    from yadunex.platform_core.rbac import services as rbac
    from yadunex.platform_core.rbac.models import Role, RoleAssignment
    from yadunex.platform_core.tenancy.models import Membership

    with tenant_context(world.b.id, user_id=world.b_admin.id):
        membership = Membership.objects.get(user=world.b_admin)
        override = rbac.create_override(
            membership=membership,
            permission_code="campus.campus.view",
            effect="allow",
            scope_type="institute",
            scope_id=None,
            reason="seed",
            actor=_full(world.b),
        )
        return {
            "campus": str(world.b1),
            "member": str(membership.id),
            "role": str(Role.objects.get(code="director").id),
            "assignment": str(RoleAssignment.objects.filter(membership=membership).first().id),
            "override": str(override.id),
            "audit": str(AuditLog.objects.first().id),
        }


def _full(institute):
    from yadunex.platform_core.rbac.authorizer import Authorizer, Grant

    return Authorizer(institute.id, None, [Grant("*.*.*", "allow", "institute", None, "role")])


# resource → (list url, detail url template, writable methods on detail)
DETAIL_RESOURCES = {
    "campus": ("/api/v1/campuses", "/api/v1/campuses/{id}", ["patch"]),
    "member": ("/api/v1/iam/members", "/api/v1/iam/members/{id}", []),
    "role": ("/api/v1/iam/roles", "/api/v1/iam/roles/{id}", ["patch"]),
    "assignment": ("/api/v1/iam/assignments", "/api/v1/iam/assignments/{id}", []),
    "override": ("/api/v1/iam/overrides", "/api/v1/iam/overrides/{id}", []),
    "audit": ("/api/v1/audit/logs", "/api/v1/audit/logs/{id}", []),
}
COMMANDS = {
    "campuses/<uuid:pk>:archive": ("campus", "/api/v1/campuses/{id}:archive", {"reason": "x"}),
    r"^iam/members/(?P<pk>[0-9a-f-]{36}):(?P<status>suspend|reactivate|end)$": (
        "member",
        "/api/v1/iam/members/{id}:suspend",
        {"reason": "x"},
    ),
    "iam/assignments/<uuid:pk>:end": ("assignment", "/api/v1/iam/assignments/{id}:end", {}),
}
# Endpoints without object ids: covered by dedicated tests (named here for the coverage meta-test).
NON_ID_ENDPOINTS = {
    "institute": "test_institute_profile_is_always_own_tenant",
    "config/settings": "tests/test_config_modules_audit.py::test_config_is_tenant_isolated",
    "config/settings/<str:key>": "tests/test_config_modules_audit.py::test_config_is_tenant_isolated",
    "config/settings/<str:key>/history": "test_config_history_is_tenant_scoped",
    "modules": "tests/test_config_modules_audit.py::test_module_disable_blocked_by_dependents_and_core_is_fixed",
    "modules/<slug:code>:enable": "test_module_toggles_are_tenant_scoped",
    "modules/<slug:code>:disable": "test_module_toggles_are_tenant_scoped",
    "billing/subscription": "tests/test_billing.py::test_tenant_billing_view_and_invoice_isolation",
    "billing/plans": "public catalog (no tenant data)",
    "billing/invoices": "tests/test_billing.py::test_tenant_billing_view_and_invoice_isolation",
    "billing/invoices/<uuid:pk>": "tests/test_billing.py::test_tenant_billing_view_and_invoice_isolation",
    "billing/plan-change-requests": "test_plan_change_requests_are_tenant_scoped",
}
COVERAGE = (
    {f"^{u[0][len('/api/v1/') :]}$" for u in DETAIL_RESOURCES.values()}
    | {f"^{u[0][len('/api/v1/') :]}/(?P<pk>[^/.]+)$" for u in DETAIL_RESOURCES.values()}
    | set(COMMANDS)
    | set(NON_ID_ENDPOINTS)
)


def test_every_tenant_endpoint_is_covered():
    from yadunex import api_v1
    from yadunex.platform_core.common.api import TenantAPIMixin

    tenant_routes = {
        str(p.pattern)
        for p in api_v1.urlpatterns
        if getattr(p.callback, "cls", None) and issubclass(p.callback.cls, TenantAPIMixin)
    }
    missing = tenant_routes - COVERAGE
    assert not missing, f"Tenant endpoints without isolation coverage: {sorted(missing)}"


@pytest.fixture
def attack(world):
    objs = b_objects(world)
    return world, objs, client_for(world.a_admin, institute_id=world.a.id)


@pytest.mark.req("FR-TEN-001")
@pytest.mark.parametrize("resource", sorted(DETAIL_RESOURCES))
def test_detail_read_and_write_of_other_tenant_returns_404(attack, resource):
    world, objs, client = attack
    list_url, detail, writable = DETAIL_RESOURCES[resource]
    url = detail.format(id=objs[resource])
    r = client.get(url)
    assert r.status_code == 404, f"{resource}: GET {r.status_code}"
    for method in writable:
        r = getattr(client, method)(url, {"name": "pwned"}, format="json")
        assert r.status_code == 404, f"{resource}: {method.upper()} {r.status_code}"
    listed = client.get(list_url, {"page_size": 200}).data["data"]
    assert objs[resource] not in {str(x["id"]) for x in listed}


@pytest.mark.parametrize("route", sorted(COMMANDS))
def test_commands_on_other_tenant_objects_return_404(attack, route):
    world, objs, client = attack
    resource, url, body = COMMANDS[route]
    r = client.post(url.format(id=objs[resource]), body, format="json")
    assert r.status_code == 404, f"{route}: {r.status_code}"


def test_cross_tenant_write_attempts_left_b_untouched(attack):
    world, objs, client = attack
    for resource, (_, detail, writable) in DETAIL_RESOURCES.items():
        for method in writable:
            getattr(client, method)(detail.format(id=objs[resource]), {"name": "pwned"}, format="json")
    b_client = client_for(world.b_admin, institute_id=world.b.id)
    assert b_client.get(f"/api/v1/campuses/{world.b1}").data["name"] == "B1 Campus"
    assert b_client.get(f"/api/v1/iam/roles/{objs['role']}").data["name"] == "Director"


@pytest.mark.req("FR-TEN-001")
def test_client_supplied_tenant_id_is_ignored(attack):
    world, objs, client = attack
    r = client.post(
        "/api/v1/campuses",
        {"code": "A3", "name": "Smuggled", "tenant": str(world.b.id), "tenant_id": str(world.b.id)},
        format="json",
    )
    assert r.status_code == 201
    with tenant_context(world.b.id):
        from yadunex.platform_core.tenancy.models import Campus

        assert not Campus.objects.filter(code="A3").exists()
    with tenant_context(world.a.id):
        assert Campus.objects.filter(code="A3").exists()


@pytest.mark.req("FR-TEN-003")
def test_other_tenant_ids_cannot_be_used_as_references(attack):
    world, objs, client = attack
    with tenant_context(world.a.id):
        from yadunex.platform_core.rbac.models import Role
        from yadunex.platform_core.tenancy.models import Membership

        a_member = str(Membership.objects.get(user=world.a_admin).id)
        a_role = str(Role.objects.get(code="faculty").id)
    attempts = [
        ("/api/v1/iam/assignments", {"membership_id": objs["member"], "role_id": a_role, "scope_type": "institute"}),
        ("/api/v1/iam/assignments", {"membership_id": a_member, "role_id": objs["role"], "scope_type": "institute"}),
        (
            "/api/v1/iam/assignments",
            {"membership_id": a_member, "role_id": a_role, "scope_type": "campus", "scope_id": objs["campus"]},
        ),
        (
            "/api/v1/iam/overrides",
            {
                "membership_id": objs["member"],
                "permission_code": "campus.campus.view",
                "effect": "allow",
                "reason": "x",
            },
        ),
        (
            "/api/v1/iam/overrides",
            {
                "membership_id": a_member,
                "permission_code": "campus.campus.view",
                "effect": "allow",
                "scope_type": "campus",
                "scope_id": objs["campus"],
                "reason": "x",
            },
        ),
        (
            "/api/v1/iam/members",
            {"email": "z@z.test", "first_name": "Z", "member_type": "staff", "primary_campus_id": objs["campus"]},
        ),
    ]
    for url, body in attempts:
        r = client.post(url, body, format="json")
        assert r.status_code == 422, f"{url} {body}: {r.status_code} {r.data}"


def test_campus_header_cannot_widen_scope(world):
    c = client_for(world.shared, institute_id=world.a.id)  # campus admin @ A1
    assert c.get("/api/v1/campuses", HTTP_X_CAMPUS_ID=str(world.a2)).data["data"] == []
    assert c.get("/api/v1/campuses", HTTP_X_CAMPUS_ID=str(world.b1)).data["data"] == []
    assert c.get("/api/v1/campuses", HTTP_X_CAMPUS_ID="not-a-uuid").data["data"] == []


def test_institute_profile_is_always_own_tenant(world):
    a = client_for(world.a_admin, institute_id=world.a.id)
    assert a.get("/api/v1/institute").data["slug"] == "alpha"
    r = a.patch("/api/v1/institute", {"display_name": "Alpha Academy", "slug": "bravo"}, format="json")
    assert r.status_code == 422  # slug is not editable by tenants
    a.patch("/api/v1/institute", {"display_name": "Alpha Academy"}, format="json")
    assert client_for(world.b_admin, institute_id=world.b.id).get("/api/v1/institute").data["display_name"] == "Bravo"


def test_config_history_is_tenant_scoped(world):
    a = client_for(world.a_admin, institute_id=world.a.id)
    a.put("/api/v1/config/settings/institute.week_start", {"value": "sunday", "reason": "x"}, format="json")
    b = client_for(world.b_admin, institute_id=world.b.id)
    assert b.get("/api/v1/config/settings/institute.week_start/history").data["data"] == []


def test_module_toggles_are_tenant_scoped(world):
    a = client_for(world.a_admin, institute_id=world.a.id)
    a.post("/api/v1/modules/leave:enable")
    b = client_for(world.b_admin, institute_id=world.b.id)
    assert {m["code"]: m["enabled"] for m in b.get("/api/v1/modules").data["data"]}["leave"] is False
    assert b.post("/api/v1/modules/leave:disable").status_code == 200  # no-op in B
    assert {m["code"]: m["enabled"] for m in a.get("/api/v1/modules").data["data"]}["leave"] is True


def test_session_bound_to_a_cannot_be_used_on_b_host(world):
    from django.test import override_settings

    with override_settings(YX_PLATFORM_BASE_DOMAIN="yadunex.test"):
        c = client_for(world.shared, institute_id=world.a.id, host="bravo.yadunex.test")
        r = c.get("/api/v1/campuses")
        assert r.status_code == 403
        assert (
            client_for(world.shared, institute_id=world.a.id, host="alpha.yadunex.test")
            .get("/api/v1/campuses")
            .status_code
            == 200
        )


def test_unbound_session_cannot_reach_tenant_endpoints(world):
    r = client_for(world.a_admin).get("/api/v1/campuses")
    assert r.status_code == 403 and r.data["code"] == "TENANT_CONTEXT_REQUIRED"


def test_plan_change_requests_are_tenant_scoped(world):
    a = client_for(world.a_admin, institute_id=world.a.id)
    a.post("/api/v1/billing/plan-change-requests", {"plan_code": "enterprise"}, format="json")
    b = client_for(world.b_admin, institute_id=world.b.id)
    assert b.get("/api/v1/billing/plan-change-requests").data["data"] == []
