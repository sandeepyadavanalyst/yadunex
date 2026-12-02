import pytest
from django.core import mail

from tests.conftest import PASSWORD, client_for, make_platform_admin

pytestmark = pytest.mark.django_db

ONBOARD = {
    "slug": "charlie",
    "legal_name": "Charlie Education Trust",
    "display_name": "Charlie Coaching",
    "institute_type": "coaching",
    "default_timezone": "Asia/Kolkata",
    "default_currency": "INR",
    "campuses": [{"code": "MAIN", "name": "Main Campus"}, {"code": "EAST", "name": "East Campus"}],
    "admin": {"email": "owner@charlie.test", "first_name": "Chandra"},
    "plan_code": "standard",
}


def platform_client(user):
    return client_for(user, amr=("pwd", "otp"))


@pytest.mark.req("FR-PLT-001")
def test_platform_console_requires_staff_and_mfa(world):
    assert client_for(world.a_admin).get("/platform/v1/institutes").status_code == 403
    r = client_for(world.root, amr=("pwd",)).get("/platform/v1/institutes")
    assert r.status_code == 401 and r.data["code"] == "MFA_REQUIRED"
    assert platform_client(world.root).get("/platform/v1/institutes").status_code == 200


def test_platform_roles_are_enforced(db):
    support = make_platform_admin("support@platform.test", role="support")
    c = platform_client(support)
    assert c.get("/platform/v1/institutes").status_code == 200
    assert c.post("/platform/v1/institutes", ONBOARD, format="json").status_code == 403
    assert c.get("/platform/v1/audit").status_code == 403


@pytest.mark.req("FR-PLT-003")
def test_onboarding_creates_isolated_ready_to_use_tenant(world, django_capture_on_commit_callbacks):
    c = platform_client(world.root)
    with django_capture_on_commit_callbacks(execute=True):
        r = c.post("/platform/v1/institutes", ONBOARD, format="json")
    assert r.status_code == 201, r.data
    assert r.data["status"] == "active"  # paid plan → active subscription → active institute
    assert mail.outbox[-1].to == ["owner@charlie.test"]
    import re

    token = re.search(r"token=([^\s]+)", mail.outbox[-1].body).group(1)
    from rest_framework.test import APIClient

    assert (
        APIClient()
        .post("/api/v1/auth/accept-invite", {"token": token, "password": PASSWORD}, format="json")
        .status_code
        == 200
    )
    login = (
        APIClient()
        .post(
            "/api/v1/auth/login",
            {"identifier": "owner@charlie.test", "password": PASSWORD, "institute_id": r.data["id"]},
            format="json",
        )
        .data
    )
    owner = APIClient()
    owner.credentials(HTTP_AUTHORIZATION=f"Bearer {login['access_token']}")
    assert sorted(x["code"] for x in owner.get("/api/v1/campuses").data["data"]) == ["EAST", "MAIN"]
    roles = {x["code"] for x in owner.get("/api/v1/iam/roles").data["data"]}
    assert {
        "institute_admin",
        "director",
        "coordinator",
        "finance_manager",
        "exam_controller",
        "inventory_manager",
        "faculty",
        "student",
        "guardian",
        "campus_admin",
    } <= roles
    # Platform staff did not become a tenant member
    assert all(m["slug"] != "charlie" for m in client_for(world.root).get("/api/v1/me/context").data["memberships"])


def test_onboarding_accepts_blank_optional_last_name(world):
    """Regression (found by E2E): forms send "" for optional fields."""
    body = {**ONBOARD, "admin": {"email": "x@charlie.test", "first_name": "X", "last_name": ""}}
    assert platform_client(world.root).post("/platform/v1/institutes", body, format="json").status_code == 201


def test_onboarding_must_fit_the_plan(world):
    """The default trial allows one campus: onboarding with two is refused and nothing is created."""
    c = platform_client(world.root)
    body = {k: v for k, v in ONBOARD.items() if k != "plan_code"}
    r = c.post("/platform/v1/institutes", body, format="json")
    assert r.status_code == 409 and r.data["code"] == "ENTITLEMENT_LIMIT_REACHED"
    assert r.data["meta"]["limit"] == 1
    assert c.get("/platform/v1/institutes", {"q": "Charlie"}).data["data"] == []
    one = {**body, "campuses": ONBOARD["campuses"][:1]}
    r = c.post("/platform/v1/institutes", one, format="json")
    assert r.status_code == 201 and r.data["status"] == "trialing"


def test_onboarding_validation(world):
    c = platform_client(world.root)
    for bad in (
        {**ONBOARD, "slug": "alpha"},
        {**ONBOARD, "slug": "admin"},
        {**ONBOARD, "campuses": []},
        {**ONBOARD, "default_timezone": "Mars/Base"},
        {**ONBOARD, "slug": "Bad Slug"},
    ):
        assert c.post("/platform/v1/institutes", bad, format="json").status_code == 422


@pytest.mark.req("FR-PLT-004")
def test_suspension_is_read_only_and_reactivation_restores(world):
    c = platform_client(world.root)
    tenant = client_for(world.a_admin, institute_id=world.a.id)
    assert c.post(f"/platform/v1/institutes/{world.a.id}:suspend", {}, format="json").status_code == 422  # reason
    assert (
        c.post(f"/platform/v1/institutes/{world.a.id}:suspend", {"reason": "unpaid"}, format="json").status_code == 200
    )
    assert tenant.get("/api/v1/campuses").status_code == 200
    r = tenant.patch(f"/api/v1/campuses/{world.a1}", {"name": "x"}, format="json")
    assert r.status_code == 403 and r.data["code"] == "TENANT_READ_ONLY"
    assert (
        client_for(world.b_admin, institute_id=world.b.id)
        .post("/api/v1/campuses", {"code": "B2", "name": "B2"}, format="json")
        .status_code
        == 201
    )  # B unaffected
    c.post(f"/platform/v1/institutes/{world.a.id}:activate", {"reason": "paid"}, format="json")
    assert tenant.patch(f"/api/v1/campuses/{world.a1}", {"name": "x"}, format="json").status_code == 200


def test_deactivation_revokes_sessions_and_blocks_login(world):
    c = platform_client(world.root)
    tenant = client_for(world.a_admin, institute_id=world.a.id)
    c.post(f"/platform/v1/institutes/{world.a.id}:deactivate", {"reason": "contract ended"}, format="json")
    assert tenant.get("/api/v1/campuses").status_code == 401
    from rest_framework.test import APIClient

    r = APIClient().post(
        "/api/v1/auth/login",
        {"identifier": "admin@alpha.test", "password": PASSWORD, "institute_id": str(world.a.id)},
        format="json",
    )
    assert r.status_code == 404
    assert (
        c.post(f"/platform/v1/institutes/{world.a.id}:suspend", {"reason": "x"}, format="json").status_code == 409
    )  # invalid transition
    assert c.post(f"/platform/v1/institutes/{world.a.id}:frobnicate", {"reason": "x"}, format="json").status_code == 404


def test_platform_dashboard_and_audit(world):
    c = platform_client(world.root)
    dash = c.get("/platform/v1/dashboard").data
    assert dash["institutes"]["total"] == 2 and dash["modules"]["catalog"] == 37
    c.post(f"/platform/v1/institutes/{world.b.id}:suspend", {"reason": "audit"}, format="json")
    log = c.get("/platform/v1/audit").data["data"]
    assert log[0]["action"] == "institute.status" and log[0]["context"]["reason"] == "audit"
    catalog = c.get("/platform/v1/catalog/modules").data["data"]
    assert next(m for m in catalog if m["code"] == "attendance")["depends_on"] == ["academics", "students", "faculty"]
