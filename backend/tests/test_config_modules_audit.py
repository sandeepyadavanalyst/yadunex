import pytest

from tests.conftest import client_for

pytestmark = pytest.mark.django_db


@pytest.mark.req("FR-CFG-002")
def test_config_resolution_override_and_lock(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    key = "/api/v1/config/settings/institute.date_format"
    assert admin.get(key).data["source"] == "default"
    assert admin.put(key, {"value": "YYYY-MM-DD", "reason": "ISO"}, format="json").status_code == 200
    r = admin.put(key, {"value": "MM/DD/YYYY", "campus_id": str(world.a1), "reason": "US campus"}, format="json")
    assert r.data["source"] == "campus" and r.data["value"] == "MM/DD/YYYY"
    assert admin.get(key, {"campus_id": str(world.a2)}).data["value"] == "YYYY-MM-DD"
    # lock at institute level → campus override is ignored and new ones are rejected
    admin.put(key, {"value": "YYYY-MM-DD", "override_mode": "locked", "reason": "standardize"}, format="json")
    assert admin.get(key, {"campus_id": str(world.a1)}).data["source"] == "institute"
    r = admin.put(key, {"value": "DD/MM/YYYY", "campus_id": str(world.a1), "reason": "x"}, format="json")
    assert r.status_code == 409
    history = admin.get(key + "/history").data["data"]
    assert [h["version"] for h in history] == [2, 1] and history[0]["override_mode"] == "locked"


def test_config_validation(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    assert (
        admin.put(
            "/api/v1/config/settings/institute.date_format", {"value": "nonsense", "reason": "x"}, format="json"
        ).status_code
        == 422
    )
    assert (
        admin.put(
            "/api/v1/config/settings/iam.password_min_length",
            {"value": 12, "campus_id": str(world.a1), "reason": "x"},
            format="json",
        ).status_code
        == 422
    )
    assert (
        admin.put("/api/v1/config/settings/institute.time_format", {"value": "24h"}, format="json").status_code == 422
    )  # reason required
    assert admin.get("/api/v1/config/settings/does.not.exist").status_code == 404


def test_config_is_tenant_isolated(world):
    a = client_for(world.a_admin, institute_id=world.a.id)
    b = client_for(world.b_admin, institute_id=world.b.id)
    a.put("/api/v1/config/settings/institute.time_format", {"value": "24h", "reason": "x"}, format="json")
    assert b.get("/api/v1/config/settings/institute.time_format").data["value"] == "12h"
    r = a.put(
        "/api/v1/config/settings/institute.time_format",
        {"value": "24h", "campus_id": str(world.b1), "reason": "x"},
        format="json",
    )
    assert r.status_code == 404


def test_campus_admin_configures_own_campus_only(world):
    c = client_for(world.shared, institute_id=world.a.id)
    url = "/api/v1/config/settings/institute.week_start"
    assert (
        c.put(url, {"value": "sunday", "campus_id": str(world.a1), "reason": "local"}, format="json").status_code == 200
    )
    assert c.put(url, {"value": "sunday", "campus_id": str(world.a2), "reason": "x"}, format="json").status_code == 403
    assert c.put(url, {"value": "sunday", "reason": "x"}, format="json").status_code == 403


@pytest.mark.req("FR-MOD-002")
def test_module_enable_requires_dependencies(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    r = admin.post("/api/v1/modules/attendance:enable")
    assert r.status_code == 409 and set(r.data["meta"]["missing_dependencies"]) == {
        "academics",
        "department",
        "students",
        "faculty",
    }
    r = admin.post("/api/v1/modules/attendance:enable", {"with_dependencies": True}, format="json")
    assert r.status_code == 200 and r.data["enabled"][-1] == "attendance"
    assert r.data["enabled"].index("department") < r.data["enabled"].index("academics")


@pytest.mark.req("FR-MOD-003")
def test_module_disable_blocked_by_dependents_and_core_is_fixed(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    admin.post("/api/v1/modules/attendance:enable", {"with_dependencies": True}, format="json")
    r = admin.post("/api/v1/modules/students:disable")
    assert r.status_code == 409 and "attendance" in r.data["meta"]["dependents"]
    assert admin.post("/api/v1/modules/attendance:disable").status_code == 200
    assert admin.post("/api/v1/modules/campus:disable").status_code == 409
    # independent per tenant
    b = client_for(world.b_admin, institute_id=world.b.id)
    mods = {m["code"]: m["enabled"] for m in b.get("/api/v1/modules").data["data"]}
    assert mods["students"] is False and mods["campus"] is True


@pytest.mark.req("FR-AUD-001")
def test_audit_trail_records_and_chains(world):
    from yadunex.platform_core.audit.services import verify_chain
    from yadunex.platform_core.common.context import tenant_context

    admin = client_for(world.a_admin, institute_id=world.a.id)
    admin.patch(f"/api/v1/campuses/{world.a1}", {"name": "North Campus"}, format="json")
    logs = admin.get("/api/v1/audit/logs", {"action": "campus.update"}).data["data"]
    assert logs[0]["changes"]["name"] == ["A1 Campus", "North Campus"]
    assert str(logs[0]["actor_user_id"]) == str(world.a_admin.id)
    with tenant_context(world.a.id):
        assert verify_chain()
    b = client_for(world.b_admin, institute_id=world.b.id)
    assert all(e["entity_id"] != str(world.a1) for e in b.get("/api/v1/audit/logs").data["data"])


def test_audit_chain_detects_forged_entries(world):
    """UPDATE/DELETE are revoked from the runtime role, but INSERT is not: a forged row must break the chain."""
    from django.utils import timezone

    from yadunex.platform_core.audit.models import AuditLog
    from yadunex.platform_core.audit.services import verify_chain
    from yadunex.platform_core.common.context import tenant_context

    with tenant_context(world.a.id):
        assert verify_chain()
        last = AuditLog.objects.order_by("-occurred_at", "-id").first()
        AuditLog.objects.create(
            occurred_at=timezone.now(),
            action="role.assign",
            entity_type="rbac.role_assignment",
            prev_hash=last.hash,
            hash="0" * 64,
        )
        assert not verify_chain()
