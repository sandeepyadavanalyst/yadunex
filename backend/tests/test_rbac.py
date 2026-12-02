import pytest

from tests.conftest import client_for, invite
from yadunex.platform_core.rbac.authorizer import ALL, Authorizer, Grant, pattern_matches

pytestmark = pytest.mark.django_db


# --- pure resolution rules (docs/05 §2) -------------------------------------------------------
def authz(*grants, campuses=("c1", "c2")):
    a = Authorizer("t", "m", list(grants))
    a._campus_ids = list(campuses)
    return a


def g(pattern, effect="allow", scope="institute", scope_id=None, source="role"):
    return Grant(pattern, effect, scope, scope_id, source)


def test_pattern_matching():
    assert pattern_matches("fees.*.view", "fees.invoice.view")
    assert pattern_matches("*.*.*", "campus.campus.delete")
    assert not pattern_matches("fees.*.view", "fees.invoice.create")
    assert not pattern_matches("fees.invoice", "fees.invoice.view")


def test_default_deny():
    assert not authz().allows("campus.campus.view")


def test_role_deny_beats_role_allow():
    a = authz(g("campus.*.*"), g("campus.campus.delete", "deny"))
    assert a.allows("campus.campus.view") and not a.allows("campus.campus.delete")


def test_user_allow_beats_role_deny_and_user_deny_beats_everything():
    assert authz(g("x.y.view", "deny"), g("x.y.view", source="user")).allows("x.y.view")
    assert not authz(g("*.*.*"), g("x.y.view", "deny", source="user")).allows("x.y.view")


def test_campus_scope_covers_only_that_campus():
    a = authz(g("campus.campus.view", scope="campus", scope_id="c1"))
    assert a.allows("campus.campus.view", "c1")
    assert not a.allows("campus.campus.view", "c2")
    assert not a.allows("campus.campus.view", None)  # institute-level target needs institute scope
    assert a.allowed_campuses("campus.campus.view") == {"c1"}


def test_institute_scope_is_all_and_campus_deny_carves_out():
    assert authz(g("a.b.view")).allowed_campuses("a.b.view") == ALL
    a = authz(g("a.b.view"), g("a.b.view", "deny", scope="campus", scope_id="c2"))
    assert a.allowed_campuses("a.b.view") == {"c1"}


def test_expired_user_override_is_ignored():
    from datetime import timedelta

    from django.utils import timezone

    expired = Grant("a.b.view", "allow", "institute", None, "user", timezone.now() - timedelta(seconds=1))
    assert not authz(expired).allows("a.b.view")


# --- enforcement through the API -------------------------------------------------------------
def test_campus_admin_sees_and_edits_only_own_campus(world):
    c = client_for(world.shared, institute_id=world.a.id)  # campus_admin @ A1
    listed = c.get("/api/v1/campuses").data["data"]
    assert [x["code"] for x in listed] == ["A1"]
    assert c.get(f"/api/v1/campuses/{world.a2}").status_code == 404
    assert c.patch(f"/api/v1/campuses/{world.a1}", {"name": "North"}, format="json").status_code == 200
    assert c.patch(f"/api/v1/campuses/{world.a2}", {"name": "x"}, format="json").status_code == 404
    assert c.post("/api/v1/campuses", {"code": "A9", "name": "New"}, format="json").status_code == 403


def test_view_only_role_gets_403_on_write_not_404(world):
    teacher, _ = invite(
        world.a,
        world.a_admin,
        "t@alpha.test",
        member_type="faculty",
        role_code="faculty",
        scope_type="campus",
        scope_campus_code="A1",
    )
    c = client_for(teacher, institute_id=world.a.id)
    assert c.get(f"/api/v1/campuses/{world.a1}").status_code == 200
    r = c.patch(f"/api/v1/campuses/{world.a1}", {"name": "x"}, format="json")
    assert r.status_code == 403 and r.data["code"] == "PERMISSION_DENIED"


def test_role_editor_and_permission_change_take_effect_immediately(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    r = admin.post(
        "/api/v1/iam/roles",
        {
            "code": "auditor",
            "name": "Academic Auditor",
            "permissions": [{"code": "audit.log.view"}, {"code": "campus.*.view"}],
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    bad = admin.post(
        "/api/v1/iam/roles", {"code": "x", "name": "x", "permissions": [{"code": "nope.nope.view"}]}, format="json"
    )
    assert bad.status_code == 422
    person, membership = invite(world.a, world.a_admin, "aud@alpha.test")
    assign = admin.post(
        "/api/v1/iam/assignments",
        {"membership_id": str(membership.id), "role_id": r.data["id"], "scope_type": "institute"},
        format="json",
    )
    assert assign.status_code == 201
    c = client_for(person, institute_id=world.a.id)
    assert c.get("/api/v1/audit/logs").status_code == 200
    admin.patch(f"/api/v1/iam/roles/{r.data['id']}", {"permissions": [{"code": "campus.*.view"}]}, format="json")
    assert c.get("/api/v1/audit/logs").status_code == 403  # rbac_version bump invalidated the cache


def test_locked_admin_role_cannot_be_edited(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    roles = admin.get("/api/v1/iam/roles").data["data"]
    admin_role = next(r for r in roles if r["code"] == "institute_admin")
    r = admin.patch(f"/api/v1/iam/roles/{admin_role['id']}", {"permissions": []}, format="json")
    assert r.status_code == 403


def test_privilege_escalation_is_blocked(world):
    """A campus admin may assign roles in their campus, but not roles holding rights they lack."""
    c = client_for(world.shared, institute_id=world.a.id)  # campus_admin @ A1
    _, target = invite(world.a, world.a_admin, "x@alpha.test")
    roles = {
        r["code"]: r["id"]
        for r in client_for(world.a_admin, institute_id=world.a.id).get("/api/v1/iam/roles").data["data"]
    }
    ok = c.post(
        "/api/v1/iam/assignments",
        {
            "membership_id": str(target.id),
            "role_id": roles["faculty"],
            "scope_type": "campus",
            "scope_id": str(world.a1),
        },
        format="json",
    )
    assert ok.status_code == 201, ok.data
    other_campus = c.post(
        "/api/v1/iam/assignments",
        {
            "membership_id": str(target.id),
            "role_id": roles["faculty"],
            "scope_type": "campus",
            "scope_id": str(world.a2),
        },
        format="json",
    )
    assert other_campus.status_code == 403
    escalate = c.post(
        "/api/v1/iam/assignments",
        {
            "membership_id": str(target.id),
            "role_id": roles["institute_admin"],
            "scope_type": "campus",
            "scope_id": str(world.a1),
        },
        format="json",
    )
    assert escalate.status_code == 403
    director = c.post(
        "/api/v1/iam/assignments",
        {
            "membership_id": str(target.id),
            "role_id": roles["director"],
            "scope_type": "campus",
            "scope_id": str(world.a1),
        },
        format="json",
    )
    assert director.status_code == 403  # director holds audit.log.view, which the campus admin lacks


def test_user_override_deny_and_system_critical_protection(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    members = admin.get("/api/v1/iam/members").data["data"]
    shared = next(m for m in members if m["email"] == "admin@bravo.test")
    r = admin.post(
        "/api/v1/iam/overrides",
        {
            "membership_id": shared["id"],
            "permission_code": "campus.campus.update",
            "effect": "deny",
            "scope_type": "institute",
            "reason": "audit hold",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    c = client_for(world.shared, institute_id=world.a.id)
    assert c.patch(f"/api/v1/campuses/{world.a1}", {"name": "x"}, format="json").status_code == 403
    me = next(m for m in members if m["email"] == "admin@alpha.test")
    r = admin.post(
        "/api/v1/iam/overrides",
        {"membership_id": me["id"], "permission_code": "iam.role.configure", "effect": "deny", "reason": "oops"},
        format="json",
    )
    assert r.status_code == 403


def test_last_institute_admin_is_protected(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    me = next(m for m in admin.get("/api/v1/iam/members").data["data"] if m["email"] == "admin@alpha.test")
    assignment = next(r for r in me["roles"] if r["role_code"] == "institute_admin")
    r = admin.post(f"/api/v1/iam/assignments/{assignment['assignment_id']}:end")
    assert r.status_code == 409
    r = admin.post(f"/iam/members/{me['id']}:suspend".join(["/api/v1", ""]), {"reason": "x"}, format="json")
    assert r.status_code == 409


def test_suspended_member_loses_access_immediately(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    shared_client = client_for(world.shared, institute_id=world.a.id)
    assert shared_client.get("/api/v1/campuses").status_code == 200
    member = next(m for m in admin.get("/api/v1/iam/members").data["data"] if m["email"] == "admin@bravo.test")
    assert (
        admin.post(
            f"/api/v1/iam/members/{member['id']}:suspend", {"reason": "investigation"}, format="json"
        ).status_code
        == 200
    )
    assert shared_client.get("/api/v1/campuses").status_code == 401  # tenant-bound sessions revoked
    # ... while their access to the other institute is untouched
    assert client_for(world.shared, institute_id=world.b.id).get("/api/v1/campuses").status_code == 200


def test_me_context_reflects_permissions_and_navigation(world):
    c = client_for(world.shared, institute_id=world.a.id)
    ctx = c.get("/api/v1/me/context").data
    assert "campus.campus.update" in ctx["permissions"]
    assert "audit.log.view" not in ctx["permissions"]
    assert {n["key"] for n in ctx["navigation"]} >= {"campuses", "iam"}
    assert "audit" not in {n["key"] for n in ctx["navigation"]}
    assert ctx["roles"][0]["role_code"] == "campus_admin"
