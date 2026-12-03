"""Announcements (audiences, scope, quotas, inbox), documents library and LMS v1."""

import io

import pytest
from django.core import mail

from tests.conftest import client_for, people_setup
from yadunex.platform_core.common.context import tenant_context

pytestmark = pytest.mark.django_db


def setup(world, *modules_to_enable):
    from yadunex.modules.academics import services as academics
    from yadunex.modules.academics.models import Section
    from yadunex.modules.students import services as students
    from yadunex.platform_core.modules import services as modules
    from yadunex.platform_core.tenancy.services import accept_invitation

    p = people_setup(world.a, world.a_admin)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        for m in modules_to_enable:
            modules.enable(m, with_dependencies=True)
        academics.update_section(Section.objects.get(id=p["section"].id), class_teacher_id=p["teacher_m"].id)
        _, g_raw = students.invite_login(p["guardian"], kind="guardian", invited_by=world.a_admin.id)
        _, s_raw = students.invite_login(
            p["student"], kind="student", invited_by=world.a_admin.id, email="aarav@alpha.test"
        )
    p["guardian_user"], _ = accept_invitation(token=g_raw, password="Guardian-Pass-2026")
    p["student_user"], _ = accept_invitation(token=s_raw, password="Student-Pass-2026")
    return p


def upload(client, data, name, purpose):
    f = io.BytesIO(data)
    f.name = name
    r = client.post("/api/v1/files", {"file": f, "purpose": purpose}, format="multipart")
    assert r.status_code == 201, r.data
    return r.data["id"]


PDF = b"%PDF-1.7\n%test"


# --- announcements -------------------------------------------------------------------------------------------
def announce(client, **body):
    defaults = {"title": "Sports day", "body": "Friday, 9am", "scope_type": "section", "groups": ["guardians"]}
    return client.post("/api/v1/comms/announcements", {**defaults, **body}, format="json")


@pytest.mark.req("FR-COM")
def test_class_teacher_messages_their_sections_parents_in_app_and_email(world, django_capture_on_commit_callbacks):
    p = setup(world, "comms")
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    preview = teacher.post(
        "/api/v1/comms/announcements:preview",
        {"scope_type": "section", "scope_id": str(p["section"].id), "groups": ["guardians"]},
        format="json",
    ).data
    assert preview["recipients"] == 1 and preview["in_app"] == 1
    # Email needs the extra permission (it spends the plan's allowance): teachers have in-app only by default.
    denied = announce(teacher, scope_id=str(p["section"].id), channels=["email"])
    assert denied.status_code == 403
    r = announce(teacher, scope_id=str(p["section"].id))
    assert r.status_code == 201, r.data
    assert r.data["report"]["recipients"] == 1 and r.data["report"]["in_app"]["total"] == 1
    guardian = client_for(p["guardian_user"], institute_id=world.a.id)
    inbox = guardian.get("/api/v1/comms/announcements").data
    assert [a["title"] for a in inbox["data"]] == ["Sports day"] and inbox["unread"] == 1
    assert guardian.get(f"/api/v1/comms/announcements/{r.data['id']}").data["read_at"] is not None
    assert (
        "report" not in guardian.get(f"/api/v1/comms/announcements/{r.data['id']}").data
    )  # recipients don't see reports
    assert guardian.get("/api/v1/comms/announcements").data["unread"] == 0
    assert teacher.get(f"/api/v1/comms/announcements/{r.data['id']}").data["report"]["in_app"]["read"] == 1

    admin = client_for(world.a_admin, institute_id=world.a.id)
    with django_capture_on_commit_callbacks(execute=True):
        r = announce(admin, scope_type="institute", groups=["guardians", "staff"], channels=["email"], title="Holiday")
    assert r.status_code == 201
    assert r.data["report"]["channels"]["email"]["sent"] >= 1
    assert any(m.subject == "Holiday" for m in mail.outbox)


def test_teachers_cannot_message_other_sections_or_the_whole_school(world):
    p = setup(world, "comms")
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    assert announce(teacher, scope_id=str(p["other_section"].id)).status_code == 403
    assert announce(teacher, scope_type="institute").status_code == 403
    guardian = client_for(p["guardian_user"], institute_id=world.a.id)
    assert announce(guardian, scope_id=str(p["section"].id)).status_code == 403


def test_over_quota_announcement_sends_nothing(world, monkeypatch):
    from yadunex.platform_core.billing import entitlements

    p = setup(world, "comms")
    real = entitlements.value
    monkeypatch.setattr(entitlements, "value", lambda code, t: 0 if code == "metered:sms_messages" else real(code, t))
    with tenant_context(world.a.id):
        from yadunex.platform_core.tenancy.models import PersonProfile

        PersonProfile.objects.filter(id=p["guardian"].person_profile_id).update(phone="+919876543210")
    admin = client_for(world.a_admin, institute_id=world.a.id)
    r = announce(admin, scope_id=str(p["section"].id), channels=["sms"])
    assert r.status_code == 402 and r.data["code"] == "QUOTA_EXHAUSTED"
    with tenant_context(world.a.id):
        from yadunex.modules.comms.models import Announcement
        from yadunex.platform_core.notify.models import Notification

        assert not Announcement.objects.exists()
        assert not Notification.objects.filter(kind="comms.announcement").exists()


def test_announcements_are_tenant_and_recipient_scoped(world):
    p = setup(world, "comms")
    r = announce(client_for(p["teacher"], institute_id=world.a.id), scope_id=str(p["section"].id))
    b = client_for(world.b_admin, institute_id=world.b.id)
    with tenant_context(world.b.id, user_id=world.b_admin.id):
        from yadunex.platform_core.modules import services as modules

        modules.enable("comms", with_dependencies=True)
    assert b.get(f"/api/v1/comms/announcements/{r.data['id']}").status_code == 404
    # A student in the section, but the announcement was for guardians only.
    student = client_for(p["student_user"], institute_id=world.a.id)
    assert student.get(f"/api/v1/comms/announcements/{r.data['id']}").status_code == 404


# --- documents -----------------------------------------------------------------------------------------------
def test_documents_reach_staff_or_everyone_in_scope(world):
    p = setup(world, "documents")
    admin = client_for(world.a_admin, institute_id=world.a.id)
    staff_doc = admin.post(
        "/api/v1/documents",
        {
            "title": "Staff handbook",
            "file_id": upload(admin, PDF, "handbook.pdf", "document"),
            "scope_type": "institute",
        },
        format="json",
    )
    assert staff_doc.status_code == 201, staff_doc.data
    section_doc = admin.post(
        "/api/v1/documents",
        {
            "title": "Grade timetable",
            "file_id": upload(admin, PDF, "tt.pdf", "document"),
            "scope_type": "section",
            "scope_id": str(p["section"].id),
            "audience": "everyone",
            "category": "Timetables",
        },
        format="json",
    )
    other_doc = admin.post(
        "/api/v1/documents",
        {
            "title": "Other section",
            "file_id": upload(admin, PDF, "o.pdf", "document"),
            "scope_type": "section",
            "scope_id": str(p["other_section"].id),
            "audience": "everyone",
        },
        format="json",
    )
    guardian = client_for(p["guardian_user"], institute_id=world.a.id)
    titles = [d["title"] for d in guardian.get("/api/v1/documents").data["data"]]
    assert titles == ["Grade timetable"]
    assert guardian.get(f"/api/v1/files/{section_doc.data['file']['id']}/content").status_code == 200
    assert guardian.get(f"/api/v1/files/{staff_doc.data['file']['id']}/content").status_code == 404
    assert guardian.get(f"/api/v1/files/{other_doc.data['file']['id']}/content").status_code == 404
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    assert "Staff handbook" in [d["title"] for d in teacher.get("/api/v1/documents").data["data"]]
    # Archiving hides it and its file at once.
    assert admin.post(f"/api/v1/documents/{section_doc.data['id']}:archive").status_code == 204
    assert guardian.get(f"/api/v1/files/{section_doc.data['file']['id']}/content").status_code == 404


def test_documents_need_permission_at_the_scope(world):
    p = setup(world, "documents")
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    fid = upload(teacher, PDF, "notes.pdf", "document")
    assert (
        teacher.post(
            "/api/v1/documents", {"title": "x", "file_id": fid, "scope_type": "institute"}, format="json"
        ).status_code
        == 403
    )
    ok = teacher.post(
        "/api/v1/documents",
        {"title": "Class notes", "file_id": fid, "scope_type": "section", "scope_id": str(p["section"].id)},
        format="json",
    )
    assert ok.status_code == 201
    admin = client_for(world.a_admin, institute_id=world.a.id)
    stolen = admin.post("/api/v1/documents", {"title": "y", "file_id": fid, "scope_type": "institute"}, format="json")
    assert stolen.status_code in (404, 422)  # someone else's (already attached) upload


# --- LMS -----------------------------------------------------------------------------------------------------
def test_teacher_publishes_students_complete_progress_is_tracked(world):
    p = setup(world, "lms")
    offering = p["offering"]
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    url = f"/api/v1/lms/offerings/{offering.id}/items"
    draft = teacher.post(url, {"title": "Chapter 1 notes", "kind": "text", "body": "Fractions"}, format="json")
    assert draft.status_code == 201 and draft.data["published"] is False
    pub = teacher.post(
        url,
        {"title": "Worksheet", "kind": "file", "file_id": upload(teacher, PDF, "ws.pdf", "lms"), "published": True},
        format="json",
    )
    assert pub.status_code == 201
    assert teacher.post(
        url, {"title": "Bad link", "kind": "link", "url": "javascript:alert(1)"}, format="json"
    ).status_code in (400, 422)

    student = client_for(p["student_user"], institute_id=world.a.id)
    courses = student.get("/api/v1/lms/courses").data["data"]
    assert any(c["offering_id"] == str(offering.id) and c["items"] == 1 and c["mode"] == "learner" for c in courses)
    items = student.get(url).data["data"]
    assert [i["title"] for i in items] == ["Worksheet"]  # drafts stay hidden
    assert student.get(f"/api/v1/files/{pub.data['file']['id']}/content").status_code == 200
    assert student.get(f"/api/v1/files/{pub.data['file']['id']}/content").status_code == 200
    assert student.post(f"/api/v1/lms/items/{pub.data['id']}:complete").data["completed"] is True
    assert student.post(f"/api/v1/lms/items/{draft.data['id']}:complete").status_code == 404
    assert student.post(url, {"title": "x", "kind": "text", "body": "y"}, format="json").status_code == 403

    guardian = client_for(p["guardian_user"], institute_id=world.a.id)
    assert guardian.get(url).data["mode"] == "family"
    assert guardian.post(f"/api/v1/lms/items/{pub.data['id']}:complete").status_code == 403  # only the student

    admin_courses = client_for(world.a_admin, institute_id=world.a.id).get("/api/v1/lms/courses").data["data"]
    assert str(offering.id) in {c["offering_id"] for c in admin_courses}  # institute-wide staff see every course
    teacher_courses = teacher.get("/api/v1/lms/courses").data["data"]
    # The class teacher may edit every subject of their section, and nothing outside it.
    assert str(offering.id) in {c["offering_id"] for c in teacher_courses if c["mode"] == "edit"}
    assert {c["section"] for c in teacher_courses} == {p["section"].name}
    progress = teacher.get(f"/api/v1/lms/offerings/{offering.id}/progress").data
    assert progress["data"][0]["completed"] == [pub.data["id"]]
    assert student.get(f"/api/v1/lms/offerings/{offering.id}/progress").status_code == 403


def test_lms_is_scoped_to_the_section_and_tenant(world):
    from yadunex.modules.academics.models import SubjectOffering

    p = setup(world, "lms")
    with tenant_context(world.a.id):
        other = SubjectOffering.objects.filter(section=p["other_section"]).first()
    student = client_for(p["student_user"], institute_id=world.a.id)
    if other:
        assert student.get(f"/api/v1/lms/offerings/{other.id}/items").status_code == 404
    b = client_for(world.b_admin, institute_id=world.b.id)
    with tenant_context(world.b.id, user_id=world.b_admin.id):
        from yadunex.platform_core.modules import services as modules

        modules.enable("lms", with_dependencies=True)
    assert b.get(f"/api/v1/lms/offerings/{p['offering'].id}/items").status_code == 404
