"""Phase 5: admissions, students, guardians, faculty and staff."""

import random
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from tests.conftest import PASSWORD, academic_setup, client_for, invite, invite_token_from_outbox, people_setup
from yadunex.platform_core.common.context import tenant_context

pytestmark = pytest.mark.django_db


def admin_a(world):
    return client_for(world.a_admin, institute_id=world.a.id)


def accept(email, password=PASSWORD):
    r = APIClient().post(
        "/api/v1/auth/accept-invite", {"token": invite_token_from_outbox(email), "password": password}, format="json"
    )
    assert r.status_code == 200, r.data
    from yadunex.platform_core.identity.models import User

    return User.objects.get(email=email)


# --- admission → enrollment (exit criterion) ----------------------------------------------------------------
@pytest.mark.req("FR-ADM")
def test_admission_to_enrollment_end_to_end(world, django_capture_on_commit_callbacks):
    acad = academic_setup(world.a, world.a_admin)
    admin = admin_a(world)
    for code in ("admissions",):
        admin.post(f"/api/v1/modules/{code}:enable", {"with_dependencies": True}, format="json")
    section = acad["section"]
    year = admin.get("/api/v1/academics/years").data["data"][0]
    today = timezone.localdate()
    cycle = admin.post(
        "/api/v1/admissions/cycles",
        {
            "name": "2026 intake",
            "academic_year_id": year["id"],
            "campus_id": str(section.campus_id),
            "opens_on": str(today),
            "closes_on": str(today + timedelta(days=30)),
            "program_level_ids": [str(section.program_level_id)],
            "form_fields": [{"key": "previous_school", "label": "Previous school", "type": "text", "required": True}],
        },
        format="json",
    ).data
    assert admin.post(f"/api/v1/admissions/cycles/{cycle['id']}:open").data["accepting"] is True

    # the public applies — no account, tenant chosen by the institute's slug
    public = APIClient()
    page = public.get("/api/v1/public/admissions/alpha").data
    assert page["cycles"][0]["id"] == cycle["id"]
    body = {
        "program_level_id": str(section.program_level_id),
        "first_name": "Kabir",
        "last_name": "Rao",
        "date_of_birth": "2016-04-02",
        "form_data": {"previous_school": "Little Steps"},
        "guardians": [
            {"first_name": "Ravi", "last_name": "Rao", "email": "ravi@parents.test", "relationship": "father"}
        ],
    }
    assert (
        public.post(
            f"/api/v1/public/admissions/alpha/cycles/{cycle['id']}/applications",
            {**body, "form_data": {}},
            format="json",
        ).status_code
        == 422
    )  # required question
    r = public.post(f"/api/v1/public/admissions/alpha/cycles/{cycle['id']}/applications", body, format="json")
    assert r.status_code == 201 and r.data["application_no"].startswith("APP/")

    apps = admin.get("/api/v1/admissions/applications").data["data"]
    app = apps[0]
    assert app["status"] == "submitted" and app["source"] == "public"
    assert admin.post(f"/api/v1/admissions/applications/{app['id']}:enroll").status_code == 409  # not offered yet
    admin.post(f"/api/v1/admissions/applications/{app['id']}:review")
    with tenant_context(world.a.id):
        from yadunex.modules.academics.models import Section

        wrong = Section.objects.exclude(program_level_id=section.program_level_id).first()
    assert (
        admin.post(
            f"/api/v1/admissions/applications/{app['id']}:offer", {"section_id": str(wrong.id)}, format="json"
        ).status_code
        == 422
    )
    assert (
        admin.post(
            f"/api/v1/admissions/applications/{app['id']}:offer", {"section_id": str(section.id)}, format="json"
        ).data["status"]
        == "offered"
    )
    with django_capture_on_commit_callbacks(execute=True):
        enrolled = admin.post(f"/api/v1/admissions/applications/{app['id']}:enroll", {}, format="json").data
    assert enrolled["status"] == "enrolled" and enrolled["student_id"]

    student = admin.get(f"/api/v1/students/students/{enrolled['student_id']}").data
    assert student["current"]["section_id"] == str(section.id) and student["current"]["roll_no"] == "1"
    assert student["admission_no"].startswith("A1/")  # {CAMPUS}/{YYYY}/{SEQ:5}
    assert student["guardians"][0]["profile"]["email"] == "ravi@parents.test"

    # the guardian got an invitation, accepts it and sees exactly their child
    assert any("ravi@parents.test" in m.to for m in mail.outbox)
    ravi = accept("ravi@parents.test")
    mine = client_for(ravi, institute_id=world.a.id).get("/api/v1/students/me").data["data"]
    assert [s["id"] for s in mine] == [str(enrolled["student_id"])]


def test_public_admissions(world):
    p = people_setup(world.a, world.a_admin)
    people_setup(world.b, world.b_admin)
    public = APIClient()
    assert public.get("/api/v1/public/admissions/nope").status_code == 404
    with tenant_context(world.b.id):
        from yadunex.modules.admissions.models import AdmissionCycle

        b_cycle = AdmissionCycle.objects.first()
    body = {"program_level_id": str(p["section"].program_level_id), "first_name": "X", "email": "x@example.test"}
    # another institute's cycle id under A's slug → not found
    assert (
        public.post(
            f"/api/v1/public/admissions/alpha/cycles/{b_cycle.id}/applications", body, format="json"
        ).status_code
        == 404
    )
    # tenant can't be smuggled in the body
    r = public.post(
        f"/api/v1/public/admissions/alpha/cycles/{p['cycle'].id}/applications",
        {**body, "tenant_id": str(world.b.id), "tenant": str(world.b.id)},
        format="json",
    )
    assert r.status_code == 201
    with tenant_context(world.b.id):
        from yadunex.modules.admissions.models import Application

        assert not Application.objects.filter(application_no=r.data["application_no"]).exists()
    # closed cycles stop accepting
    admin_a(world).post(f"/api/v1/admissions/cycles/{p['cycle'].id}:closed")
    assert (
        public.post(
            f"/api/v1/public/admissions/alpha/cycles/{p['cycle'].id}/applications", body, format="json"
        ).status_code
        == 409
    )


# --- guardians & relationship scopes -------------------------------------------------------------------------
def test_guardian_sees_all_and_only_their_children(world, django_capture_on_commit_callbacks):
    p = people_setup(world.a, world.a_admin)
    admin = admin_a(world)
    sid = str(p["student"].id)
    # a sibling added with the same guardian email is linked to the SAME guardian
    sib = admin.post(
        "/api/v1/students/students",
        {
            "first_name": "Anya",
            "campus_id": str(p["section"].campus_id),
            "section_id": str(p["other_section"].id),
            "date_of_birth": "2018-01-01",
            "guardians": [{"first_name": "Meera", "email": "MEERA@alpha.test", "relationship": "mother"}],
        },
        format="json",
    ).data
    assert sib["guardians"][0]["guardian_id"] == str(p["guardian"].id)
    assert sib["guardians"][0]["children"] == 2
    unrelated = admin.post(
        "/api/v1/students/students", {"first_name": "Zoe", "campus_id": str(world.a1)}, format="json"
    ).data
    with django_capture_on_commit_callbacks(execute=True):
        assert admin.post(f"/api/v1/students/guardians/{p['guardian'].id}:invite-login").status_code == 200
    meera = accept("meera@alpha.test")
    g = client_for(meera, institute_id=world.a.id)
    assert {s["id"] for s in g.get("/api/v1/students/me").data["data"]} == {sid, sib["id"]}
    assert {s["id"] for s in g.get("/api/v1/students/students").data["data"]} == {sid, sib["id"]}
    assert g.get(f"/api/v1/students/students/{sid}").data["profile"]["date_of_birth"] is not None  # sensitive ok
    assert g.get(f"/api/v1/students/students/{unrelated['id']}").status_code == 404
    assert g.get("/api/v1/academics/sections").status_code == 403  # guardians are not staff
    # unlinking takes effect immediately (rbac_version bump)
    link_id = next(x["link_id"] for x in admin.get(f"/api/v1/students/students/{sib['id']}").data["guardians"])
    admin.post(f"/api/v1/students/guardian-links/{link_id}:remove")
    assert {s["id"] for s in g.get("/api/v1/students/me").data["data"]} == {sid}


def test_student_login_sees_only_self(world, django_capture_on_commit_callbacks):
    p = people_setup(world.a, world.a_admin)
    admin = admin_a(world)
    with django_capture_on_commit_callbacks(execute=True):
        r = admin.post(
            f"/api/v1/students/students/{p['student'].id}:invite-login", {"email": "aarav@kids.test"}, format="json"
        )
    assert r.status_code == 200 and r.data["has_login"]
    aarav = accept("aarav@kids.test")
    c = client_for(aarav, institute_id=world.a.id)
    assert [s["id"] for s in c.get("/api/v1/students/students").data["data"]] == [str(p["student"].id)]
    assert c.get("/api/v1/students/guardians").data["data"] == []  # a student does not browse guardians


def test_teacher_sees_students_of_the_classes_they_teach(world):
    p = people_setup(world.a, world.a_admin)
    teacher = client_for(p["teacher"], institute_id=world.a.id)
    ids = {s["id"] for s in teacher.get("/api/v1/students/students").data["data"]}
    assert ids == {str(p["student"].id)}
    other = (
        admin_a(world)
        .post(
            "/api/v1/students/students",
            {"first_name": "Other", "campus_id": str(p["section"].campus_id), "section_id": str(p["other_section"].id)},
            format="json",
        )
        .data
    )
    assert teacher.get(f"/api/v1/students/students/{other['id']}").status_code == 404
    assert teacher.get(f"/api/v1/students/students/{p['student'].id}").data["profile"].get("date_of_birth") is None
    assert (
        teacher.patch(f"/api/v1/students/students/{p['student'].id}", {"first_name": "X"}, format="json").status_code
        == 403
    )


def test_student_visibility_filter_matches_object_decisions(world):
    """Property test over random grants at every level, including single students and subject offerings."""
    from yadunex.modules.academics.models import SubjectOffering
    from yadunex.modules.students import scoping
    from yadunex.modules.students import services as students
    from yadunex.modules.students.models import Student
    from yadunex.platform_core.rbac.authorizer import Authorizer, Grant

    p = people_setup(world.a, world.a_admin)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        from yadunex.modules.academics.models import Section

        for i, sec in enumerate(Section.objects.all()[:6]):
            students.create_student(first_name=f"S{i}", campus_id=sec.campus_id, section_id=sec.id)
        students.create_student(first_name="Unplaced", campus_id=world.a2)
        rng = random.Random(7)
        rows = list(Student.objects.select_related("current_enrollment__section__program_level__program__org_unit"))
        nodes = {
            "campus": {str(world.a1), str(world.a2)},
            "section": {str(s.current_enrollment.section_id) for s in rows if s.current_enrollment},
            "program": {
                str(s.current_enrollment.section.program_level.program_id) for s in rows if s.current_enrollment
            },
            "student": {str(s.id) for s in rows},
            "subject_offering": {str(i) for i in SubjectOffering.objects.values_list("id", flat=True)},
        }
        code = "students.student.view"
        for _ in range(150):
            grants = []
            for _ in range(rng.randint(0, 6)):
                stype = rng.choice(["institute", "campus", "program", "section", "student", "subject_offering"])
                sid = None if stype == "institute" else rng.choice(sorted(nodes[stype]))
                grants.append(Grant(code, rng.choice(["allow", "deny"]), stype, sid, rng.choice(["role", "user"])))
            authz = Authorizer(world.a.id, None, grants)
            expected = {str(s.id) for s in rows if scoping.can_see_student(authz, code, s)}
            visible = scoping.visible_students(authz, code, Student.objects.all())
            got = set() if visible is None else {str(i) for i in visible.values_list("id", flat=True)}
            assert got == expected, grants
    assert p


# --- lifecycle --------------------------------------------------------------------------------------
def test_transfer_requires_a_different_approver(world):
    p = people_setup(world.a, world.a_admin)
    admin = admin_a(world)
    t = str(p["transfer"].id)
    r = admin.post(f"/api/v1/students/transfers/{t}:approve")
    assert r.status_code == 403  # the admin requested it
    director, d_m = invite(
        world.a, world.a_admin, "dir@alpha.test", role_code="campus_admin", scope_type="campus", scope_campus_code="A1"
    )
    r = client_for(director, institute_id=world.a.id).post(f"/api/v1/students/transfers/{t}:approve")
    assert r.status_code == 200 and r.data["status"] == "completed"
    s = admin.get(f"/api/v1/students/students/{p['student'].id}").data
    assert s["current"]["section_id"] == str(p["other_section"].id)
    assert [e["status"] for e in s["enrollments"]] == ["active", "transferred"]


def test_promotion_and_graduation(world):
    p = people_setup(world.a, world.a_admin)
    admin = admin_a(world)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        from yadunex.modules.academics import services as academics
        from yadunex.modules.academics.models import AcademicYear
        from yadunex.modules.students import services as students

        cur = AcademicYear.objects.get(status="current")
        nxt = academics.create_year(
            label="next", start_date=cur.end_date + timedelta(days=1), end_date=cur.end_date + timedelta(days=365)
        )
        level2 = p["section"].program_level.program.levels.get(sequence=p["section"].program_level.sequence + 1)
        dst = academics.create_section(
            campus_id=p["section"].campus_id, academic_year_id=nxt.id, program_level_id=level2.id, name="Next A"
        )
        stay = students.create_student(first_name="Stay", campus_id=p["section"].campus_id, section_id=p["section"].id)
    r = admin.post(
        "/api/v1/students/promotions",
        {"from_section_id": str(p["section"].id), "to_section_id": str(dst.id), "detain_student_ids": [str(stay.id)]},
        format="json",
    )
    assert r.data == {"promoted": 1, "detained": 1, "graduated": 0}
    s = admin.get(f"/api/v1/students/students/{p['student'].id}").data
    assert s["current"]["section_id"] == str(dst.id) and s["enrollments"][1]["status"] == "promoted"
    r = admin.post("/api/v1/students/promotions", {"from_section_id": str(dst.id), "graduate": True}, format="json")
    assert r.data["graduated"] == 1
    assert admin.get(f"/api/v1/students/students/{p['student'].id}").data["status"] == "graduated"


def test_promotion_rejects_other_tenant_sections(world):
    pa = people_setup(world.a, world.a_admin)
    pb = people_setup(world.b, world.b_admin)
    r = admin_a(world).post(
        "/api/v1/students/promotions",
        {"from_section_id": str(pa["section"].id), "to_section_id": str(pb["section"].id)},
        format="json",
    )
    assert r.status_code == 422


def test_withdraw_and_student_limit(world):
    p = people_setup(world.a, world.a_admin)
    admin = admin_a(world)
    assert admin.post(f"/api/v1/students/students/{p['student'].id}:withdraw", {}, format="json").status_code == 422
    assert (
        admin.post(
            f"/api/v1/students/students/{p['student'].id}:withdraw", {"reason": "moved city"}, format="json"
        ).data["status"]
        == "withdrawn"
    )
    platform = client_for(world.root, amr=("pwd", "otp"))
    platform.post(
        f"/platform/v1/institutes/{world.a.id}/overrides",
        {"feature_code": "limit:max_students", "value": 0, "reason": "t"},
        format="json",
    )
    r = admin.post("/api/v1/students/students", {"first_name": "Over", "campus_id": str(world.a1)}, format="json")
    assert r.status_code == 409 and r.data["meta"]["feature"] == "limit:max_students"


def test_bulk_import_is_all_or_nothing(world):
    p = people_setup(world.a, world.a_admin)
    admin = admin_a(world)
    good = {
        "first_name": "Imp",
        "campus_code": "A1",
        "section": p["section"].name,
        "guardian_first_name": "Gita",
        "guardian_email": "gita@x.test",
        "guardian_relationship": "mother",
    }
    bad = {"first_name": "", "campus_code": "ZZ", "date_of_birth": "31/12/2015"}
    preview = admin.post("/api/v1/students/imports:preview", {"rows": [good, bad]}, format="json").data
    assert not preview["valid"] and {e["field"] for e in preview["errors"]} == {
        "first_name",
        "campus_code",
        "date_of_birth",
    }
    assert admin.post("/api/v1/students/imports:commit", {"rows": [good, bad]}, format="json").status_code == 422
    before = len(admin.get("/api/v1/students/students").data["data"])
    r = admin.post("/api/v1/students/imports:commit", {"rows": [good, {**good, "first_name": "Imp2"}]}, format="json")
    assert r.data["created"] == 2
    assert len(admin.get("/api/v1/students/students").data["data"]) == before + 2


def test_import_cannot_target_other_tenants(world):
    pa = people_setup(world.a, world.a_admin)
    people_setup(world.b, world.b_admin)
    r = admin_a(world).post(
        "/api/v1/students/imports:preview", {"rows": [{"first_name": "X", "campus_code": "B1"}]}, format="json"
    )
    assert r.data["errors"][0]["field"] == "campus_code"
    assert pa


# --- faculty & staff, numbering -----------------------------------------------------------------------
def test_faculty_and_staff_directories(world, django_capture_on_commit_callbacks):
    p = people_setup(world.a, world.a_admin)
    admin = admin_a(world)
    with django_capture_on_commit_callbacks(execute=True):
        r = admin.post(
            "/api/v1/people/faculty",
            {
                "email": "newprof@alpha.test",
                "first_name": "Nita",
                "campus_ids": [str(world.a1), str(world.a2)],
                "designation": "Lecturer",
            },
            format="json",
        )
    assert r.status_code == 201 and sorted(r.data["campus_ids"]) == sorted([str(world.a1), str(world.a2)])
    assert any("newprof@alpha.test" in m.to for m in mail.outbox)
    rows = {f["employee_no"]: f for f in admin.get("/api/v1/people/faculty").data["data"]}
    assert set(rows) == {"EMP0001", "EMP0003"}  # EMP0002 went to the staff member created in the fixture
    assert rows["EMP0001"]["teaching_load"] == 1  # the fixture teacher teaches one subject
    shared = client_for(world.shared, institute_id=world.a.id)  # campus admin @ A1
    assert (
        shared.post(
            "/api/v1/people/faculty",
            {"email": "x@alpha.test", "first_name": "X", "campus_ids": [str(world.a2)]},
            format="json",
        ).status_code
        == 403
    )
    assert len(admin.get("/api/v1/people/staff").data["data"]) == 1
    assert p


def test_numbering_patterns_are_configurable(world):
    academic_setup(world.a, world.a_admin)
    admin = admin_a(world)
    admin.post("/api/v1/modules/students:enable", {"with_dependencies": True}, format="json")
    admin.put(
        "/api/v1/config/settings/numbering.admission_no",
        {"value": {"pattern": "{INST}-{SEQ:3}", "reset": "never", "per_campus": False}, "reason": "simpler"},
        format="json",
    )
    a = admin.post("/api/v1/students/students", {"first_name": "N1", "campus_id": str(world.a1)}, format="json").data
    b = admin.post("/api/v1/students/students", {"first_name": "N2", "campus_id": str(world.a2)}, format="json").data
    assert (a["admission_no"], b["admission_no"]) == ("ALPHA-001", "ALPHA-002")
    bad = admin.put(
        "/api/v1/config/settings/numbering.admission_no", {"value": {"pattern": "NO-SEQ"}, "reason": "x"}, format="json"
    )
    assert bad.status_code == 422


# --- review fixes ----------------------------------------------------------------------------------------
def _offered_application(world, p, guardian_email, guardian_name="Someone Else"):
    from yadunex.modules.admissions import services as admissions

    with tenant_context(world.a.id, user_id=world.a_admin.id):
        first, last = guardian_name.split(" ", 1)
        app = admissions.submit(
            p["cycle"],
            program_level_id=p["section"].program_level_id,
            first_name="Neha",
            guardians=[{"first_name": first, "last_name": last, "email": guardian_email}],
            source="public",
        )
        admissions.transition(app, "review", decided_by=world.a_admin.id)
        admissions.transition(app, "offer", decided_by=world.a_admin.id, section_id=p["section"].id)
        return app


def test_enrollment_never_silently_links_an_existing_guardian(world, django_capture_on_commit_callbacks):
    """The applicant types the guardian email; a match would hand that guardian access to the child."""
    p = people_setup(world.a, world.a_admin)
    app = _offered_application(world, p, "MEERA@alpha.test")  # Aarav's mother's email, someone else's name
    admin = admin_a(world)
    url = f"/api/v1/admissions/applications/{app.id}:enroll"
    r = admin.post(url, {}, format="json")
    assert r.status_code == 409 and r.data["code"] == "GUARDIAN_MATCH_UNCONFIRMED"
    [match] = r.data["meta"]["matches"]
    assert match["guardian_id"] == str(p["guardian"].id)
    assert match["existing_name"] == "Meera Mehta" and match["applicant_entered_name"] == "Someone Else"
    with tenant_context(world.a.id):
        from yadunex.modules.admissions.models import Application
        from yadunex.modules.students.models import GuardianLink

        assert Application.objects.get(id=app.id).status == "offered"  # nothing happened
        assert GuardianLink.objects.filter(guardian=p["guardian"]).count() == 1
    # Confirming an unrelated id does not count.
    assert admin.post(url, {"confirm_guardian_ids": [str(p["student"].id)]}, format="json").status_code == 409
    with django_capture_on_commit_callbacks(execute=True):
        ok = admin.post(url, {"confirm_guardian_ids": [match["guardian_id"]]}, format="json")
    assert ok.status_code == 200, ok.data
    with tenant_context(world.a.id):
        assert GuardianLink.objects.filter(guardian=p["guardian"]).count() == 2


def _clerk(world, scopes):
    """A clerk who may view/update students only within the given (scope_type, scope_id) assignments."""
    from yadunex.platform_core.rbac import services as rbac

    user, membership = invite(world.a, world.a_admin, "clerk@alpha.test")
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        role = rbac.create_role(
            code="student_clerk",
            name="Student clerk",
            permissions=[{"code": c, "effect": "allow"} for c in ("students.student.view", "students.student.update")],
        )
        for scope_type, scope_id in scopes:
            rbac.assign_role(membership=membership, role=role, scope_type=scope_type, scope_id=scope_id, actor=None)
    return client_for(user, institute_id=world.a.id)


def test_enroll_command_requires_scope_on_the_destination_section(world):
    from yadunex.modules.academics import services as academics
    from yadunex.modules.students import services as students

    p = people_setup(world.a, world.a_admin)
    section = p["section"]
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        unplaced = students.create_student(first_name="Unplaced", campus_id=section.campus_id)
        elsewhere = academics.create_section(
            campus_id=world.a2,
            academic_year_id=section.academic_year_id,
            program_level_id=section.program_level_id,
            name="A2 section",
        )
    clerk = _clerk(world, [("campus", section.campus_id)])
    url = f"/api/v1/students/students/{unplaced.id}:enroll"
    # Moving the student into another campus needs rights there too.
    assert clerk.post(url, {"section_id": str(elsewhere.id)}, format="json").status_code == 403
    ok = clerk.post(url, {"section_id": str(section.id)}, format="json")
    assert ok.status_code == 200, ok.data
    assert ok.data["current"]["section_id"] == str(section.id)


def test_date_of_birth_cannot_be_overwritten_without_seeing_it(world):
    p = people_setup(world.a, world.a_admin)
    clerk = _clerk(world, [("section", p["section"].id)])
    url = f"/api/v1/students/students/{p['student'].id}"
    assert clerk.get(url).data["profile"].get("date_of_birth") is None
    assert clerk.patch(url, {"date_of_birth": "2015-01-01"}, format="json").status_code == 403
    assert clerk.patch(url, {"first_name": "Aaru"}, format="json").status_code == 200
    assert admin_a(world).patch(url, {"date_of_birth": "2015-01-01"}, format="json").status_code == 200


def test_section_capacity_is_enforced(world):
    from yadunex.modules.academics.models import Section
    from yadunex.modules.students import services as students
    from yadunex.platform_core.common.errors import ValidationFailed

    p = people_setup(world.a, world.a_admin)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        section = Section.objects.get(id=p["other_section"].id)
        section.capacity = 1
        section.save(update_fields=["capacity"])
        students.create_student(first_name="First", campus_id=section.campus_id, section_id=section.id)
        with pytest.raises(ValidationFailed) as exc:
            students.create_student(first_name="Second", campus_id=section.campus_id, section_id=section.id)
        assert exc.value.errors[0]["code"] == "capacity"
