"""Leave management (balances, working days, approvals with separation of duties) and staff attendance."""

import io
from datetime import timedelta

import pytest
from django.utils import timezone

from tests.conftest import client_for, invite
from yadunex.platform_core.common.context import tenant_context

pytestmark = pytest.mark.django_db


def next_monday():
    today = timezone.localdate()
    return today + timedelta(days=7 - today.weekday())


def setup(world):
    """Enable the modules; a faculty member on campus A1; the shared user is campus admin of A1 (approver)."""
    from yadunex.platform_core.modules import services as modules
    from yadunex.platform_core.rbac import services as rbac
    from yadunex.platform_core.rbac.models import Role
    from yadunex.platform_core.tenancy.models import Membership

    teacher, tm = invite(world.a, world.a_admin, "t1@alpha.test", member_type="faculty")
    other, om = invite(world.a, world.a_admin, "t2@alpha.test", member_type="faculty")
    a2_admin, a2m = invite(
        world.a,
        world.a_admin,
        "a2admin@alpha.test",
        role_code="campus_admin",
        scope_type="campus",
        scope_campus_code="A2",
    )
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        modules.enable("leave", with_dependencies=True)
        modules.enable("hr_attendance", with_dependencies=True)
        Membership.objects.filter(id__in=[tm.id, om.id]).update(primary_campus_id=world.a1)
        faculty = Role.objects.get(code="faculty")
        for m in (tm, om):
            rbac.assign_role(membership=m, role=faculty, scope_type="campus", scope_id=world.a1, actor=None)
    return {"teacher": teacher, "tm": tm, "other": other, "om": om, "a2_admin": a2_admin}


def types(client):
    return {t["code"]: t["id"] for t in client.get("/api/v1/leave/types").data["data"]}


def apply(client, leave_type_id, start, end, **extra):
    body = {
        "leave_type_id": leave_type_id,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "reason": "family",
        **extra,
    }
    return client.post("/api/v1/leave/requests", body, format="json")


@pytest.mark.req("FR-LV")
def test_apply_approve_with_balances_and_notifications(world):
    s = setup(world)
    teacher = client_for(s["teacher"], institute_id=world.a.id)
    casual = types(teacher)["casual"]
    mon = next_monday()
    r = apply(teacher, casual, mon, mon + timedelta(days=6))  # Mon..Sun → 6 working days (Sunday is off)
    assert r.status_code == 201, r.data
    assert r.data["days"] == "6.0" and r.data["status"] == "pending"
    bal = {b["code"]: b for b in teacher.get("/api/v1/leave/balances").data["data"]}
    assert bal["casual"]["pending"] == "6.0" and bal["casual"]["available"] == "6.0"

    approver = client_for(world.shared, institute_id=world.a.id)  # campus admin of A1
    pending = approver.get("/api/v1/leave/requests", {"view": "approvals", "status": "pending"}).data["data"]
    assert [p["id"] for p in pending] == [r.data["id"]]
    kinds = [n["kind"] for n in approver.get("/api/v1/me/notifications").data["data"]]
    assert "leave.requested" in kinds
    ok = approver.post(f"/api/v1/leave/requests/{r.data['id']}:approve", {}, format="json")
    assert ok.status_code == 200 and ok.data["status"] == "approved"
    bal = {b["code"]: b for b in teacher.get("/api/v1/leave/balances").data["data"]}
    assert bal["casual"]["used"] == "6.0" and bal["casual"]["available"] == "6.0"
    assert "leave.approved" in [n["kind"] for n in teacher.get("/api/v1/me/notifications").data["data"]]


def test_overlap_balance_half_day_and_holidays(world):
    from yadunex.modules.academics.models import AcademicYear
    from yadunex.platform_core.modules import services as modules

    s = setup(world)
    teacher = client_for(s["teacher"], institute_id=world.a.id)
    t = types(teacher)
    mon = next_monday()
    assert apply(teacher, t["casual"], mon, mon).status_code == 201
    overlap = apply(teacher, t["sick"], mon, mon + timedelta(days=1))
    assert overlap.status_code == 422 and overlap.data["errors"][0]["code"] == "overlap"
    too_much = apply(teacher, t["casual"], mon + timedelta(days=7), mon + timedelta(days=20))
    assert too_much.status_code == 422 and too_much.data["errors"][0]["code"] == "insufficient_balance"
    half = apply(teacher, t["sick"], mon + timedelta(days=1), mon + timedelta(days=1), half_day=True)
    assert half.data["days"] == "0.5"
    assert (
        apply(teacher, t["unpaid"], mon + timedelta(days=7), mon + timedelta(days=40)).status_code == 201
    )  # unlimited

    # Holidays in the academic calendar are not counted.
    from tests.conftest import academic_setup

    academic_setup(world.a, world.a_admin)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        modules.enable("academics", with_dependencies=True)
        from yadunex.modules.academics import services as academics

        year = AcademicYear.objects.filter(
            start_date__lte=mon + timedelta(days=50), end_date__gte=mon + timedelta(days=50)
        ).first()
        assert year is not None, "the K-12 template year must cover the test dates"
        wed = mon + timedelta(days=51)
        academics.create_event(
            academic_year_id=year.id, title="Festival", event_type="holiday", start_date=wed, end_date=wed
        )
        r = apply(teacher, t["earned"], mon + timedelta(days=49), mon + timedelta(days=53))  # Mon..Fri with a holiday
        assert r.data["days"] == "4.0"


def test_separation_of_duties_and_scope(world):
    s = setup(world)
    admin = client_for(world.a_admin, institute_id=world.a.id)
    own = apply(admin, types(admin)["casual"], next_monday(), next_monday())
    assert own.status_code == 201
    assert admin.post(f"/api/v1/leave/requests/{own.data['id']}:approve", {}, format="json").status_code == 409

    teacher = client_for(s["teacher"], institute_id=world.a.id)
    r = apply(teacher, types(teacher)["casual"], next_monday(), next_monday())
    a2 = client_for(s["a2_admin"], institute_id=world.a.id)  # campus admin of the OTHER campus
    assert a2.get("/api/v1/leave/requests", {"view": "approvals"}).data["data"] == []
    assert a2.post(f"/api/v1/leave/requests/{r.data['id']}:approve", {}, format="json").status_code == 404
    colleague = client_for(s["other"], institute_id=world.a.id)
    assert colleague.post(f"/api/v1/leave/requests/{r.data['id']}:approve", {}, format="json").status_code == 404
    assert colleague.get("/api/v1/leave/requests", {"view": "approvals"}).status_code == 403
    b = client_for(world.b_admin, institute_id=world.b.id)
    with tenant_context(world.b.id, user_id=world.b_admin.id):
        from yadunex.platform_core.modules import services as modules

        modules.enable("leave", with_dependencies=True)
    assert b.post(f"/api/v1/leave/requests/{r.data['id']}:approve", {}, format="json").status_code == 404


def test_reject_needs_a_note_and_cancellation_rules(world):
    s = setup(world)
    teacher = client_for(s["teacher"], institute_id=world.a.id)
    t = types(teacher)
    approver = client_for(world.shared, institute_id=world.a.id)
    r = apply(teacher, t["casual"], next_monday(), next_monday())
    assert approver.post(f"/api/v1/leave/requests/{r.data['id']}:reject", {}, format="json").status_code == 422
    assert (
        approver.post(f"/api/v1/leave/requests/{r.data['id']}:reject", {"note": "exams week"}, format="json").data[
            "status"
        ]
        == "rejected"
    )
    r2 = apply(teacher, t["casual"], next_monday(), next_monday())
    assert (
        approver.post(f"/api/v1/leave/requests/{r2.data['id']}:cancel", {}, format="json").status_code == 404
    )  # not theirs
    assert (
        teacher.post(f"/api/v1/leave/requests/{r2.data['id']}:cancel", {}, format="json").data["status"] == "cancelled"
    )


def test_supporting_document_is_visible_to_requester_and_approver_only(world):
    s = setup(world)
    admin = client_for(world.a_admin, institute_id=world.a.id)
    admin.post(
        "/api/v1/leave/types",
        {"code": "medical", "name": "Medical leave", "annual_quota": "20", "requires_attachment": True},
        format="json",
    )
    teacher = client_for(s["teacher"], institute_id=world.a.id)
    medical = types(teacher)["medical"]
    assert apply(teacher, medical, next_monday(), next_monday()).status_code == 422  # document missing
    f = io.BytesIO(b"%PDF-1.7\n%certificate")
    f.name = "certificate.pdf"
    fid = teacher.post("/api/v1/files", {"file": f, "purpose": "attachment"}, format="multipart").data["id"]
    r = apply(teacher, medical, next_monday(), next_monday(), attachment_id=fid)
    assert r.status_code == 201 and r.data["attachment"]["name"] == "certificate.pdf"
    assert teacher.get(f"/api/v1/files/{fid}/content").status_code == 200
    assert client_for(world.shared, institute_id=world.a.id).get(f"/api/v1/files/{fid}/content").status_code == 200
    assert client_for(s["other"], institute_id=world.a.id).get(f"/api/v1/files/{fid}/content").status_code == 404
    # Someone else can't attach the teacher's upload to their own request.
    other = client_for(s["other"], institute_id=world.a.id)
    stolen = apply(
        other, medical, next_monday() + timedelta(days=7), next_monday() + timedelta(days=7), attachment_id=fid
    )
    assert stolen.status_code == 404


def test_staff_check_in_out_and_day_register(world):
    s = setup(world)
    teacher = client_for(s["teacher"], institute_id=world.a.id)
    assert teacher.post("/api/v1/hr/attendance:check-out").status_code == 409  # not checked in yet
    assert teacher.post("/api/v1/hr/attendance:check-in").data["status"] == "present"
    assert teacher.post("/api/v1/hr/attendance:check-in").status_code == 409
    assert teacher.post("/api/v1/hr/attendance:check-out").data["check_out"] is not None
    assert teacher.get("/api/v1/hr/attendance/me").data["today"]["status"] == "present"

    # The other teacher is on approved leave today.
    other = client_for(s["other"], institute_id=world.a.id)
    today = timezone.localdate()
    r = apply(other, types(other)["unpaid"], today, today)
    if r.status_code == 201:  # today may be a weekly off
        client_for(world.shared, institute_id=world.a.id).post(
            f"/api/v1/leave/requests/{r.data['id']}:approve", {}, format="json"
        )

    manager = client_for(world.shared, institute_id=world.a.id)
    reg = {row["membership_id"]: row for row in manager.get("/api/v1/hr/attendance/day").data["data"]}
    assert reg[str(s["tm"].id)]["status"] == "present"
    if r.status_code == 201:
        assert reg[str(s["om"].id)]["status"] == "on_leave"
    marked = manager.post(
        "/api/v1/hr/attendance/day",
        {"date": today.isoformat(), "marks": [{"membership_id": str(s["om"].id), "status": "absent"}]},
        format="json",
    )
    assert marked.status_code == 200
    a2 = client_for(s["a2_admin"], institute_id=world.a.id)  # campus A2: A1 staff are out of scope
    assert str(s["tm"].id) not in {row["membership_id"] for row in a2.get("/api/v1/hr/attendance/day").data["data"]}
    out = a2.post(
        "/api/v1/hr/attendance/day",
        {"date": today.isoformat(), "marks": [{"membership_id": str(s["tm"].id), "status": "absent"}]},
        format="json",
    )
    assert out.status_code == 422
    assert teacher.get("/api/v1/hr/attendance/day").status_code == 403
