"""Student attendance: who may mark, offline-safe sync (idempotency, conflicts), edit window, alerts, views."""

import uuid
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from tests.conftest import client_for, invite, people_setup
from yadunex.platform_core.common.context import tenant_context

pytestmark = pytest.mark.django_db


def setup(world, *, class_teacher=True):
    from yadunex.modules.academics import services as academics
    from yadunex.modules.academics.models import Section
    from yadunex.platform_core.modules import services as modules

    p = people_setup(world.a, world.a_admin)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        modules.enable("attendance", with_dependencies=True)
        if class_teacher:
            academics.update_section(Section.objects.get(id=p["section"].id), class_teacher_id=p["teacher_m"].id)
    return p


def op(p, statuses, *, day=None, base=None, op_id=None, **extra):
    return {
        "op_id": str(op_id or uuid.uuid4()),
        "section_id": str(p["section"].id),
        "date": (day or timezone.localdate()).isoformat(),
        "marks": [{"student_id": str(sid), "status": st} for sid, st in statuses],
        **({"base_version": base} if base is not None else {}),
        **extra,
    }


def sync(client, *ops):
    r = client.post("/api/v1/attendance/sync", {"ops": list(ops)}, format="json")
    assert r.status_code == 200, r.data
    return r.data["results"]


def config(world, key, value):
    from yadunex.platform_core.configuration import services as cfg

    with tenant_context(world.a.id, user_id=world.a_admin.id):
        cfg.set_value(key, value, reason="test")


@pytest.mark.req("FR-ATT")
def test_class_teacher_marks_and_replay_is_idempotent(world):
    p = setup(world)
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    sid = p["student"].id
    first = op(p, [(sid, "present")])
    [r1] = sync(teacher, first)
    assert r1["status"] == "applied" and r1["changed"] == 1 and r1["version"] == 1
    [r2] = sync(teacher, first)  # the offline queue retried after a dropped response
    assert r2["status"] == "applied" and r2.get("replayed") is True and r2["version"] == 1
    reg = teacher.get(
        "/api/v1/attendance/register", {"section_id": str(p["section"].id), "date": timezone.localdate()}
    ).data
    assert reg["taken"] and reg["version"] == 1 and reg["can_mark"]
    assert [s["status"] for s in reg["students"]] == ["present"]
    with tenant_context(world.a.id):
        from yadunex.modules.attendance.models import AttendanceMark, SyncOp

        assert AttendanceMark.objects.count() == 1 and SyncOp.objects.count() == 1


def test_only_the_class_teacher_or_admins_mark_a_daily_register(world):
    p = setup(world, class_teacher=False)
    teacher = client_for(p["teacher"], institute_id=world.a.id)  # teaches a subject, not the class
    [r] = sync(teacher, op(p, [(p["student"].id, "present")]))
    assert r["status"] == "rejected" and r["code"] == "forbidden"
    [r] = sync(client_for(world.a_admin, institute_id=world.a.id), op(p, [(p["student"].id, "present")]))
    assert r["status"] == "applied"


def test_offline_edit_conflicting_with_a_newer_change_is_reported_not_overwritten(world):
    p = setup(world)
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    admin = client_for(world.a_admin, institute_id=world.a.id)
    sid = p["student"].id
    [r] = sync(teacher, op(p, [(sid, "absent")]))
    assert r["version"] == 1
    # While the teacher's phone is offline, the office corrects the mark: the student arrived.
    [r] = sync(admin, op(p, [(sid, "present")], base=1))
    assert r["status"] == "applied" and r["version"] == 2
    # The phone comes back online with an edit made against version 1.
    stale = op(p, [(sid, "late")], base=1)
    [r] = sync(teacher, stale)
    assert r["status"] == "conflict"
    assert r["conflicts"] == [{"student_id": str(sid), "server_status": "present", "client_status": "late"}]
    with tenant_context(world.a.id):
        from yadunex.modules.attendance.models import AttendanceMark

        assert AttendanceMark.objects.get().status == "present"
    # The teacher reviews and chooses to keep theirs.
    [r] = sync(teacher, op(p, [(sid, "late")], base=1, force=True))
    assert r["status"] == "applied" and r["version"] == 3


def test_edit_window_and_corrections(world):
    from yadunex.modules.students.models import Enrollment

    p = setup(world)
    day = timezone.localdate() - timedelta(days=5)
    with tenant_context(world.a.id):
        Enrollment.objects.filter(student=p["student"]).update(start_date=day - timedelta(days=1))
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    [r] = sync(teacher, op(p, [(p["student"].id, "present")], day=day))
    assert r["code"] == "edit_window_closed"
    admin = client_for(world.a_admin, institute_id=world.a.id)
    [r] = sync(admin, op(p, [(p["student"].id, "present")], day=day))
    assert r["code"] == "reason_required"
    [r] = sync(admin, op(p, [(p["student"].id, "present")], day=day, reason="register lost in transit"))
    assert r["status"] == "applied"
    with tenant_context(world.a.id):
        from yadunex.platform_core.audit.models import AuditLog

        assert AuditLog.objects.filter(action="attendance.correct").exists()


def test_bad_ops_are_isolated_and_validated(world):
    p = setup(world)
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    good = op(p, [(p["student"].id, "present")])
    future = op(p, [(p["student"].id, "present")], day=timezone.localdate() + timedelta(days=1))
    stranger = op(p, [(uuid.uuid4(), "present")])
    results = sync(teacher, future, good, stranger)
    assert [r["status"] for r in results] == ["rejected", "applied", "rejected"]
    assert results[0]["code"] == "future_date" and results[2]["code"] == "not_enrolled"


def test_low_attendance_alerts_guardians_once_a_month(world, django_capture_on_commit_callbacks):
    p = setup(world)
    config(world, "attendance.alert_min_sessions", 1)
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    with django_capture_on_commit_callbacks(execute=True):
        [r] = sync(teacher, op(p, [(p["student"].id, "absent")]))
    assert r["status"] == "applied"
    with tenant_context(world.a.id):
        from yadunex.modules.attendance.models import AttendanceAlert
        from yadunex.platform_core.notify.models import Delivery, Notification

        alert = AttendanceAlert.objects.get()
        assert alert.percentage == 0 and alert.threshold == 75
        assert Notification.objects.filter(kind="attendance.low").exists()  # the class teacher, in-app
        assert Delivery.objects.filter(kind="attendance.low", channel="email", status="sent").exists()
    assert any("Low attendance" in m.subject for m in mail.outbox)
    with django_capture_on_commit_callbacks(execute=True):
        sync(teacher, op(p, [(p["student"].id, "absent")], day=timezone.localdate() - timedelta(days=0), base=None))
    with tenant_context(world.a.id):
        assert AttendanceAlert.objects.count() == 1


def test_alert_quota_exhaustion_never_blocks_marking(world, monkeypatch):
    from yadunex.platform_core.billing import entitlements

    p = setup(world)
    config(world, "attendance.alert_min_sessions", 1)
    real = entitlements.value
    monkeypatch.setattr(entitlements, "value", lambda code, t: 0 if code == "metered:email_messages" else real(code, t))
    [r] = sync(client_for(p["teacher"], institute_id=world.a.id), op(p, [(p["student"].id, "absent")]))
    assert r["status"] == "applied"
    with tenant_context(world.a.id):
        from yadunex.modules.attendance.models import AttendanceAlert

        assert AttendanceAlert.objects.get().delivery["error"] == "quota_exhausted"


def test_guardian_and_teacher_views_are_scoped(world, django_capture_on_commit_callbacks):
    p = setup(world)
    sync(client_for(p["teacher"], institute_id=world.a.id), op(p, [(p["student"].id, "late")]))
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    summary = teacher.get(f"/api/v1/attendance/sections/{p['section'].id}/summary").data
    assert summary["data"][0]["late"] == 1 and summary["data"][0]["percentage"] == 100  # late counts by default
    from yadunex.modules.students import services as students

    with tenant_context(world.a.id, user_id=world.a_admin.id), django_capture_on_commit_callbacks(execute=True):
        _, raw = students.invite_login(p["guardian"], kind="guardian", invited_by=world.a_admin.id)
    from yadunex.platform_core.tenancy.services import accept_invitation

    guardian_user, _ = accept_invitation(token=raw, password="Guardian-Pass-2026")
    guardian = client_for(guardian_user, institute_id=world.a.id)
    mine = guardian.get(f"/api/v1/attendance/students/{p['student'].id}/summary")
    assert mine.status_code == 200 and mine.data["totals"]["late"] == 1
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        other = students.create_student(
            first_name="Other", campus_id=p["section"].campus_id, section_id=p["section"].id
        )
    assert guardian.get(f"/api/v1/attendance/students/{other.id}/summary").status_code == 404
    assert (
        guardian.post(
            "/api/v1/attendance/sync", {"ops": [op(p, [(p["student"].id, "present")])]}, format="json"
        ).status_code
        == 403
    )


def test_my_classes_lists_what_the_teacher_can_take(world):
    p = setup(world)
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    rows = teacher.get("/api/v1/attendance/my-classes").data["data"]
    assert [(r["section_id"], r["taken"]) for r in rows] == [(str(p["section"].id), False)]
    sync(teacher, op(p, [(p["student"].id, "present")]))
    assert teacher.get("/api/v1/attendance/my-classes").data["data"][0]["taken"] is True


def test_other_tenants_sections_are_invisible(world):
    p = setup(world)
    b_admin = client_for(world.b_admin, institute_id=world.b.id)
    with tenant_context(world.b.id, user_id=world.b_admin.id):
        from yadunex.platform_core.modules import services as modules

        modules.enable("attendance", with_dependencies=True)
    assert (
        b_admin.get(
            "/api/v1/attendance/register", {"section_id": str(p["section"].id), "date": timezone.localdate()}
        ).status_code
        == 404
    )
    [r] = sync(b_admin, op(p, [(p["student"].id, "absent")]))
    assert r["status"] == "rejected" and r["code"] == "not_found"
    assert b_admin.get(f"/api/v1/attendance/sections/{p['section'].id}/summary").status_code == 404
    assert b_admin.get(f"/api/v1/attendance/students/{p['student'].id}/summary").status_code == 404


def test_op_ids_cannot_be_hijacked_across_members(world):
    p = setup(world)
    shared = uuid.uuid4()
    [r] = sync(client_for(p["teacher"], institute_id=world.a.id), op(p, [(p["student"].id, "present")], op_id=shared))
    assert r["status"] == "applied"
    [r] = sync(client_for(world.a_admin, institute_id=world.a.id), op(p, [(p["student"].id, "absent")], op_id=shared))
    assert r["status"] == "rejected" and r["code"] == "op_id_reused"


def test_module_must_be_enabled(world):
    p = people_setup(world.a, world.a_admin)
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    assert teacher.get("/api/v1/attendance/my-classes").status_code in (403, 404)
    invite(world.a, world.a_admin, "noop@alpha.test")
