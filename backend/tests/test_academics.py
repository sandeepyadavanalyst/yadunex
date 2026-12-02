"""Phase 4: academic foundation, scoped RBAC, timetable, institute templates."""

import random
from datetime import date

import pytest

from tests.conftest import PASSWORD, academic_setup, client_for, invite
from yadunex.platform_core.common.context import tenant_context

pytestmark = pytest.mark.django_db


def admin_a(world):
    return client_for(world.a_admin, institute_id=world.a.id)


def platform(world):
    return client_for(world.root, amr=("pwd", "otp"))


# --- templates (phase exit criterion: three reference institutes configured purely via the API) ---------------
@pytest.mark.req("FR-CFG-007")
def test_templates_configure_three_reference_institutes(world, django_capture_on_commit_callbacks):
    from rest_framework.test import APIClient

    from tests.conftest import invite_token_from_outbox

    expected = {"k12": (3, 12), "college": (1, 2), "coaching": (2, 4)}  # programs, sections
    for code, (programs, sections) in expected.items():
        with django_capture_on_commit_callbacks(execute=True):
            r = platform(world).post(
                "/platform/v1/institutes",
                {
                    "slug": f"ref-{code}",
                    "legal_name": code,
                    "display_name": f"Reference {code}",
                    "institute_type": "school",
                    "plan_code": "professional",
                    "campuses": [{"code": "MAIN", "name": "Main"}],
                    "admin": {"email": f"admin@{code}.test", "first_name": "A"},
                },
                format="json",
            )
        institute_id = r.data["id"]
        APIClient().post(
            "/api/v1/auth/accept-invite",
            {"token": invite_token_from_outbox(f"admin@{code}.test"), "password": PASSWORD},
            format="json",
        )
        tokens = (
            APIClient()
            .post(
                "/api/v1/auth/login",
                {"identifier": f"admin@{code}.test", "password": PASSWORD, "institute_id": institute_id},
                format="json",
            )
            .data
        )
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access_token']}")
        summary = c.post("/api/v1/academics/templates:apply", {"template": code}, format="json")
        assert summary.status_code == 201, summary.data
        assert summary.data["programs"] == programs and summary.data["sections"] == sections
        assert set(summary.data["modules_enabled"]) >= {"department", "academics", "timetable"}
        assert len(c.get("/api/v1/academics/sections", {"page_size": 200}).data["data"]) == sections
        years = c.get("/api/v1/academics/years").data["data"]
        assert years[0]["status"] == "current" and len(years[0]["terms"]) == 2
        assert len(c.get("/api/v1/timetable/bell-schedules").data["data"]) == 1
        # a template applies once; afterwards the structure is ordinary editable data
        assert c.post("/api/v1/academics/templates:apply", {"template": code}, format="json").status_code == 409
    term = c.get("/api/v1/config/settings/academics.terminology.section").data
    assert term["value"] == "Batch"  # coaching institutes call sections "batches"


def test_template_apply_requires_permission(world):
    shared = client_for(world.shared, institute_id=world.a.id)  # campus admin
    assert shared.post("/api/v1/academics/templates:apply", {"template": "k12"}, format="json").status_code == 403


# --- scoped RBAC ------------------------------------------------------------------------------------------
def test_teacher_scopes_are_derived_from_teaching_assignments(world):
    acad = academic_setup(world.a, world.a_admin)
    teacher = client_for(acad["teacher"], institute_id=world.a.id)  # NO manual role at all
    sections = teacher.get("/api/v1/academics/sections", {"page_size": 200}).data["data"]
    assert [s["id"] for s in sections] == [str(acad["section"].id)]
    offerings = teacher.get("/api/v1/academics/offerings", {"page_size": 200}).data["data"]
    assert [o["id"] for o in offerings] == [str(acad["offering"].id)]
    assert str(teacher.get("/api/v1/academics/me/teaching").data["data"][0]["offering_id"]) == str(acad["offering"].id)
    # another section of the same campus is invisible (404, not 403)
    with tenant_context(world.a.id):
        from yadunex.modules.academics.models import Section

        other = Section.objects.exclude(id=acad["section"].id).first()
    assert teacher.get(f"/api/v1/academics/sections/{other.id}").status_code == 404
    # unassigning removes access immediately (derived assignment ended, rbac_version bumped)
    admin_a(world).post(f"/api/v1/academics/teaching/{acad['ta'].id}:end")
    assert teacher.get("/api/v1/academics/sections").status_code == 403


def test_class_teacher_gets_section_scope(world):
    acad = academic_setup(world.a, world.a_admin)
    with tenant_context(world.a.id):
        from yadunex.modules.academics.models import Section

        other = Section.objects.exclude(id=acad["section"].id).order_by("name").first()
    r = admin_a(world).patch(
        f"/api/v1/academics/sections/{other.id}", {"class_teacher_id": str(acad["teacher_m"].id)}, format="json"
    )
    assert r.status_code == 200
    teacher = client_for(acad["teacher"], institute_id=world.a.id)
    ids = {s["id"] for s in teacher.get("/api/v1/academics/sections", {"page_size": 200}).data["data"]}
    assert ids == {str(acad["section"].id), str(other.id)}
    # class teacher sees ALL offerings of their section, not just the one they teach
    offs = teacher.get(f"/api/v1/academics/sections/{other.id}/offerings").data["data"]
    assert len(offs) > 1


def test_program_and_org_unit_scopes(world):
    academic_setup(world.a, world.a_admin)
    admin = admin_a(world)
    programs = {p["code"]: p for p in admin.get("/api/v1/academics/programs").data["data"]}
    roles = {r["code"]: r["id"] for r in admin.get("/api/v1/iam/roles").data["data"]}
    hod, hod_m = invite(world.a, world.a_admin, "hod@alpha.test", member_type="staff")
    assert (
        admin.post(
            "/api/v1/iam/assignments",
            {
                "membership_id": str(hod_m.id),
                "role_id": roles["coordinator"],
                "scope_type": "program",
                "scope_id": programs["SECONDARY"]["id"],
            },
            format="json",
        ).status_code
        == 201
    )
    c = client_for(hod, institute_id=world.a.id)
    names = {s["program_level"] for s in c.get("/api/v1/academics/sections", {"page_size": 200}).data["data"]}
    assert names == {"Grade 9", "Grade 10", "Grade 11", "Grade 12"}
    # may create a section in that program, not in another
    year = admin.get("/api/v1/academics/years").data["data"][0]["id"]
    sec_level = programs["SECONDARY"]["levels"][0]["id"]
    pri_level = programs["PRIMARY"]["levels"][0]["id"]
    ok = c.post(
        "/api/v1/academics/sections",
        {"campus_id": str(world.a1), "academic_year_id": year, "program_level_id": sec_level, "name": "Grade 9 B"},
        format="json",
    )
    assert ok.status_code == 201, ok.data
    denied = c.post(
        "/api/v1/academics/sections",
        {"campus_id": str(world.a1), "academic_year_id": year, "program_level_id": pri_level, "name": "Grade 1 B"},
        format="json",
    )
    assert denied.status_code == 403
    # org-unit scope covers the whole subtree (Secondary School → Middle + Secondary programs)
    units = {u["code"]: u["id"] for u in admin.get("/api/v1/academics/departments").data["data"]}
    head, head_m = invite(world.a, world.a_admin, "head@alpha.test", member_type="staff")
    admin.post(
        "/api/v1/iam/assignments",
        {
            "membership_id": str(head_m.id),
            "role_id": roles["coordinator"],
            "scope_type": "org_unit",
            "scope_id": units["SEC"],
        },
        format="json",
    )
    levels = {
        s["program_level"]
        for s in client_for(head, institute_id=world.a.id)
        .get("/api/v1/academics/sections", {"page_size": 200})
        .data["data"]
    }
    assert levels == {"Grade 6", "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12"}


def test_list_filter_always_matches_object_level_decisions(world):
    """Property test: for random mixes of role/user allow/deny grants at every scope level, the queryset filter
    returns exactly the sections for which `allows()` is true."""
    from yadunex.modules.academics import scoping
    from yadunex.modules.academics.models import Section
    from yadunex.platform_core.rbac.authorizer import ALL, NONE, Authorizer, Grant

    academic_setup(world.a, world.a_admin)
    rng = random.Random(42)
    with tenant_context(world.a.id):
        sections = list(Section.objects.select_related("program_level__program__org_unit"))
        nodes = {
            "campus": {str(s.campus_id) for s in sections},
            "program": {str(s.program_level.program_id) for s in sections},
            "section": {str(s.id) for s in sections},
            "org_unit": {p.strip("/").split("/")[0] for p in {s.program_level.program.org_unit.path for s in sections}},
        }
        code = "academics.section.view"
        for _ in range(150):
            grants = []
            for _ in range(rng.randint(0, 5)):
                stype = rng.choice(["institute", "campus", "program", "section", "org_unit"])
                sid = None if stype == "institute" else rng.choice(sorted(nodes[stype]))
                grants.append(Grant(code, rng.choice(["allow", "deny"]), stype, sid, rng.choice(["role", "user"])))
            authz = Authorizer(world.a.id, None, grants)
            expected = {str(s.id) for s in sections if authz.allows(code, target=scoping.section_of(s))}
            f = authz.query_filter(code, scoping.SECTION_FIELDS)
            qs = Section.objects.all()
            got = (
                set()
                if f == NONE
                else {str(i) for i in (qs if f == ALL else qs.filter(f).distinct()).values_list("id", flat=True)}
            )
            assert got == expected, grants


# --- validation ------------------------------------------------------------------------------------------
def test_section_validation(world):
    academic_setup(world.a, world.a_admin)
    admin = admin_a(world)
    year = admin.get("/api/v1/academics/years").data["data"][0]
    level = admin.get("/api/v1/academics/programs").data["data"][0]["levels"][0]["id"]
    body = {"campus_id": str(world.a1), "academic_year_id": year["id"], "program_level_id": level, "name": "X"}
    assert admin.post("/api/v1/academics/sections", body, format="json").status_code == 201
    assert admin.post("/api/v1/academics/sections", body, format="json").status_code == 422  # duplicate
    other = admin.post(
        "/api/v1/academics/years",
        {"label": "A2-only", "start_date": "2030-06-01", "end_date": "2031-05-31", "campus_id": str(world.a2)},
        format="json",
    )
    r = admin.post("/api/v1/academics/sections", {**body, "academic_year_id": other.data["id"]}, format="json")
    assert r.status_code == 422 and "another campus" in str(r.data)
    assert (
        admin.post(
            "/api/v1/academics/years",
            {"label": "bad", "start_date": "2030-06-01", "end_date": "2030-05-01"},
            format="json",
        ).status_code
        == 422
    )


def test_years_have_one_current_per_campus_scope(world):
    academic_setup(world.a, world.a_admin)
    admin = admin_a(world)
    new = admin.post(
        "/api/v1/academics/years",
        {"label": "2099-00", "start_date": "2099-06-01", "end_date": "2100-05-31"},
        format="json",
    ).data
    admin.post(f"/api/v1/academics/years/{new['id']}:make-current")
    statuses = {y["label"]: y["status"] for y in admin.get("/api/v1/academics/years").data["data"]}
    assert statuses["2099-00"] == "current" and list(statuses.values()).count("current") == 1
    r = admin.post(
        f"/api/v1/academics/years/{new['id']}:add-term",
        {"name": "Outside", "start_date": "2101-01-01", "end_date": "2101-02-01"},
        format="json",
    )
    assert r.status_code == 422


def test_department_tree_moves_and_cycles(world):
    academic_setup(world.a, world.a_admin)
    admin = admin_a(world)
    units = {u["code"]: u for u in admin.get("/api/v1/academics/departments").data["data"]}
    child = admin.post(
        "/api/v1/academics/departments",
        {"code": "MATHS", "name": "Maths Dept", "parent_id": units["SEC"]["id"]},
        format="json",
    ).data
    assert child["path"] == f"{units['SEC']['path']}{child['id']}/"
    r = admin.patch(f"/api/v1/academics/departments/{units['SEC']['id']}", {"parent_id": child["id"]}, format="json")
    assert r.status_code == 422  # cannot move under own descendant
    moved = admin.patch(
        f"/api/v1/academics/departments/{child['id']}", {"parent_id": units["PRI"]["id"]}, format="json"
    ).data
    assert moved["path"].startswith(units["PRI"]["path"])
    assert (
        admin.post(
            f"/api/v1/academics/departments/{units['PRI']['id']}:archive", {"reason": "x"}, format="json"
        ).status_code
        == 409
    )  # has children and programs


def test_module_enable_grants_defaults_but_respects_explicit_denies(world):
    from yadunex.platform_core.modules import services as modules
    from yadunex.platform_core.rbac.models import Role, RolePermission

    with tenant_context(world.a.id, user_id=world.a_admin.id):
        coord = Role.objects.get(code="coordinator")
        RolePermission.objects.filter(role=coord, permission_code__startswith="academics.").delete()
        RolePermission.objects.create(role=coord, permission_code="academics.section.create", effect="deny")
        modules.enable("academics", with_dependencies=True)
        grants = dict(RolePermission.objects.filter(role=coord).values_list("permission_code", "effect"))
    assert grants["academics.section.view"] == "allow"
    assert grants["academics.section.create"] == "deny"


# --- timetable ---------------------------------------------------------------------------------------------
def _setup_two_sections(world):
    acad = academic_setup(world.a, world.a_admin)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        from yadunex.modules.academics import services as academics
        from yadunex.modules.academics.models import Section, SubjectOffering

        other = Section.objects.filter(campus_id=acad["section"].campus_id).exclude(id=acad["section"].id).first()
        other_offering = SubjectOffering.objects.filter(section=other).first()
        academics.assign_teacher(other_offering, membership_id=acad["teacher_m"].id)
    return acad, other, other_offering


def test_timetable_clashes_are_reported_and_nothing_is_saved(world):
    acad, other, other_offering = _setup_two_sections(world)
    admin = admin_a(world)
    url = f"/api/v1/timetable/versions/{acad['version'].id}/slots"
    period = str(acad["period"].id)
    # Monday P1 is already taken by the teacher in room R101: same teacher + same room, different section
    r = admin.put(
        url,
        {
            "slots": [
                {
                    "day_of_week": 1,
                    "period_id": period,
                    "section_id": str(other.id),
                    "offering_id": str(other_offering.id),
                    "room_id": str(acad["room"].id),
                }
            ]
        },
        format="json",
    )
    assert r.status_code == 409
    messages = [c["message"] for c in r.data["meta"]["conflicts"]]
    assert any("Teacher already booked" in m for m in messages)
    assert any("Room already booked" in m for m in messages)
    assert len(admin.get(url).data["data"]) == 1  # nothing saved
    # the same lesson on Tuesday is fine
    r = admin.put(
        url,
        {
            "slots": [
                {
                    "day_of_week": 2,
                    "period_id": period,
                    "section_id": str(other.id),
                    "offering_id": str(other_offering.id),
                    "room_id": str(acad["room"].id),
                }
            ]
        },
        format="json",
    )
    assert r.status_code == 200 and len(admin.get(url).data["data"]) == 2


def _breaks(world, acad):
    with tenant_context(world.a.id):
        return [str(p.id) for p in acad["bell"].periods.all() if p.is_break]


def test_timetable_slot_rules(world):
    acad, other, other_offering = _setup_two_sections(world)
    admin = admin_a(world)
    url = f"/api/v1/timetable/versions/{acad['version'].id}/slots"
    period = str(acad["period"].id)
    breaks = _breaks(world, acad)
    r = admin.put(
        url,
        {
            "slots": [
                {
                    "day_of_week": 7,
                    "period_id": period,
                    "section_id": str(other.id),
                    "offering_id": str(other_offering.id),
                },
                {
                    "day_of_week": 3,
                    "period_id": breaks[0],
                    "section_id": str(other.id),
                    "offering_id": str(other_offering.id),
                },
                {
                    "day_of_week": 3,
                    "period_id": period,
                    "section_id": str(other.id),
                    "offering_id": str(acad["offering"].id),
                },
            ]
        },
        format="json",
    )
    assert r.status_code == 409
    messages = [c["message"] for c in r.data["meta"]["conflicts"]]
    assert any("not a working day" in m for m in messages)
    assert any("break" in m for m in messages)
    assert any("not offered to the section" in m for m in messages)
    assert len(admin.get(url).data["data"]) == 1


def test_publish_supersedes_and_published_is_immutable(world):
    acad = academic_setup(world.a, world.a_admin)
    admin = admin_a(world)
    v1 = str(acad["version"].id)
    assert admin.post(f"/api/v1/timetable/versions/{v1}:publish").data["status"] == "published"
    assert admin.put(f"/api/v1/timetable/versions/{v1}/slots", {"slots": []}, format="json").status_code == 409
    v2 = admin.post(f"/api/v1/timetable/versions/{v1}:copy", {"name": "Term 2"}, format="json").data
    assert v2["status"] == "draft" and len(admin.get(f"/api/v1/timetable/versions/{v2['id']}/slots").data["data"]) == 1
    admin.post(f"/api/v1/timetable/versions/{v2['id']}:publish")
    statuses = {v["name"]: v["status"] for v in admin.get("/api/v1/timetable/versions").data["data"]}
    assert statuses == {"Main timetable": "superseded", "Term 2": "published"}


def test_cross_campus_teacher_clash_uses_real_clock_times(world):
    acad = academic_setup(world.a, world.a_admin)
    admin = admin_a(world)
    admin.post(f"/api/v1/timetable/versions/{acad['version'].id}:publish")  # teacher: Mon P1 08:00 at A1
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        from yadunex.modules.academics import services as academics
        from yadunex.modules.academics.models import AcademicYear, ProgramLevel, Subject

        year = AcademicYear.objects.get(status="current")
        section = academics.create_section(
            campus_id=world.a2,
            academic_year_id=year.id,
            name="A2 Grade 1",
            program_level_id=ProgramLevel.objects.first().id,
        )
        offering = academics.add_offering(section, subject_id=Subject.objects.first().id)
        academics.assign_teacher(offering, membership_id=acad["teacher_m"].id)
    from datetime import time

    bell = admin.post(
        "/api/v1/timetable/bell-schedules",
        {
            "campus_id": str(world.a2),
            "name": "Shifted",
            "periods": [{"name": "P1", "start_time": "08:20", "end_time": "09:00"}],
        },
        format="json",
    ).data
    v = admin.post(
        "/api/v1/timetable/versions",
        {"campus_id": str(world.a2), "academic_year_id": str(year.id), "period_template_id": bell["id"], "name": "A2"},
        format="json",
    ).data
    r = admin.put(
        f"/api/v1/timetable/versions/{v['id']}/slots",
        {
            "slots": [
                {
                    "day_of_week": 1,
                    "period_id": bell["periods"][0]["id"],
                    "section_id": str(section.id),
                    "offering_id": str(offering.id),
                }
            ]
        },
        format="json",
    )
    assert r.status_code == 409 and "another campus" in r.data["meta"]["conflicts"][0]["message"]
    assert acad["period"].start_time == time(8, 0)


def test_teacher_sees_only_own_lessons(world):
    acad, other, other_offering = _setup_two_sections(world)
    admin = admin_a(world)
    url = f"/api/v1/timetable/versions/{acad['version'].id}/slots"
    # schedule the other section with a different (unassigned) offering on Tuesday, taught by nobody we know
    with tenant_context(world.a.id):
        from yadunex.modules.academics.models import SubjectOffering

        unrelated = SubjectOffering.objects.filter(section=other).exclude(id=other_offering.id).first()
    admin.put(
        url,
        {
            "slots": [
                {
                    "day_of_week": 2,
                    "period_id": str(acad["period"].id),
                    "section_id": str(other.id),
                    "offering_id": str(unrelated.id),
                }
            ]
        },
        format="json",
    )
    assert len(admin.get(url).data["data"]) == 2
    teacher = client_for(acad["teacher"], institute_id=world.a.id)
    mine = teacher.get(url).data["data"]
    assert [lesson["offering_id"] for lesson in mine] == [str(acad["offering"].id)]
    admin.post(f"/api/v1/timetable/versions/{acad['version'].id}:publish")
    with tenant_context(world.a.id):
        subject_name = acad["offering"].subject.name
    assert teacher.get("/api/v1/timetable/me").data["data"][0]["subject"] == subject_name


def test_bell_schedule_validation(world):
    academic_setup(world.a, world.a_admin)
    admin = admin_a(world)
    r = admin.post(
        "/api/v1/timetable/bell-schedules",
        {
            "campus_id": str(world.a2),
            "name": "Bad",
            "periods": [
                {"name": "P1", "start_time": "08:00", "end_time": "09:00"},
                {"name": "P2", "start_time": "08:30", "end_time": "09:30"},
            ],
        },
        format="json",
    )
    assert r.status_code == 422 and "overlap" in str(r.data)


def test_calendar_events(world):
    academic_setup(world.a, world.a_admin)
    admin = admin_a(world)
    year = admin.get("/api/v1/academics/years").data["data"][0]
    day = year["start_date"]
    r = admin.post(
        "/api/v1/academics/calendar",
        {
            "academic_year_id": year["id"],
            "title": "Founders Day",
            "event_type": "holiday",
            "start_date": day,
            "end_date": day,
        },
        format="json",
    )
    assert r.status_code == 201
    assert (
        admin.post(
            "/api/v1/academics/calendar",
            {
                "academic_year_id": year["id"],
                "title": "x",
                "event_type": "event",
                "start_date": "1999-01-01",
                "end_date": "1999-01-02",
            },
            format="json",
        ).status_code
        == 422
    )
    with tenant_context(world.a.id):
        from yadunex.modules.academics.services import is_holiday

        assert is_holiday(date.fromisoformat(day), world.a1)
