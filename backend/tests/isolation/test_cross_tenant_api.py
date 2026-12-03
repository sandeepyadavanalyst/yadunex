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
    from tests.conftest import people_setup
    from yadunex.modules.academics.models import AcademicYear, CalendarEvent, Program, Subject
    from yadunex.modules.department.models import OrgUnit

    acad = people_setup(world.b, world.b_admin)
    with tenant_context(world.b.id, user_id=world.b_admin.id):
        from yadunex.modules.academics import services as academics

        year = AcademicYear.objects.get(status="current")
        event = academics.create_event(
            academic_year_id=year.id,
            title="Founders Day",
            event_type="holiday",
            start_date=year.start_date,
            end_date=year.start_date,
        )
        acad_ids = {
            "department": str(OrgUnit.objects.first().id),
            "year": str(year.id),
            "program": str(Program.objects.first().id),
            "subject": str(Subject.objects.first().id),
            "room": str(acad["room"].id),
            "section": str(acad["section"].id),
            "offering": str(acad["offering"].id),
            "teaching": str(acad["ta"].id),
            "calendar": str(CalendarEvent.objects.get(id=event.id).id),
            "bell": str(acad["bell"].id),
            "version": str(acad["version"].id),
            "student": str(acad["student"].id),
            "guardian": str(acad["guardian"].id),
            "link": str(acad["link"].id),
            "transfer": str(acad["transfer"].id),
            "cycle": str(acad["cycle"].id),
            "application": str(acad["application"].id),
            "faculty": str(acad["faculty"].id),
            "staff": str(acad["staff"].id),
        }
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
            **acad_ids,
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
    "department": ("/api/v1/academics/departments", "/api/v1/academics/departments/{id}", ["patch"]),
    "year": ("/api/v1/academics/years", "/api/v1/academics/years/{id}", []),
    "program": ("/api/v1/academics/programs", "/api/v1/academics/programs/{id}", []),
    "subject": ("/api/v1/academics/subjects", "/api/v1/academics/subjects/{id}", []),
    "room": ("/api/v1/academics/rooms", "/api/v1/academics/rooms/{id}", []),
    "section": ("/api/v1/academics/sections", "/api/v1/academics/sections/{id}", ["patch"]),
    "offering": ("/api/v1/academics/offerings", "/api/v1/academics/offerings/{id}", ["delete"]),
    "teaching": ("/api/v1/academics/teaching", "/api/v1/academics/teaching/{id}", []),
    "calendar": ("/api/v1/academics/calendar", "/api/v1/academics/calendar/{id}", []),
    "bell": ("/api/v1/timetable/bell-schedules", "/api/v1/timetable/bell-schedules/{id}", []),
    "version": ("/api/v1/timetable/versions", "/api/v1/timetable/versions/{id}", []),
    "student": ("/api/v1/students/students", "/api/v1/students/students/{id}", ["patch"]),
    "guardian": ("/api/v1/students/guardians", "/api/v1/students/guardians/{id}", []),
    "transfer": ("/api/v1/students/transfers", "/api/v1/students/transfers/{id}", []),
    "cycle": ("/api/v1/admissions/cycles", "/api/v1/admissions/cycles/{id}", []),
    "application": ("/api/v1/admissions/applications", "/api/v1/admissions/applications/{id}", []),
    "faculty": ("/api/v1/people/faculty", "/api/v1/people/faculty/{id}", ["patch"]),
    "staff": ("/api/v1/people/staff", "/api/v1/people/staff/{id}", []),
}
COMMANDS = {
    "campuses/<uuid:pk>:archive": ("campus", "/api/v1/campuses/{id}:archive", {"reason": "x"}),
    r"^iam/members/(?P<pk>[0-9a-f-]{36}):(?P<status>suspend|reactivate|end)$": (
        "member",
        "/api/v1/iam/members/{id}:suspend",
        {"reason": "x"},
    ),
    "iam/assignments/<uuid:pk>:end": ("assignment", "/api/v1/iam/assignments/{id}:end", {}),
    "academics/departments/<uuid:pk>:archive": (
        "department",
        "/api/v1/academics/departments/{id}:archive",
        {"reason": "x"},
    ),
    r"^academics/years/(?P<pk>[0-9a-f-]{36}):(?P<command>make-current|add-term)$": (
        "year",
        "/api/v1/academics/years/{id}:make-current",
        {},
    ),
    "academics/sections/<uuid:pk>/offerings": ("section", "/api/v1/academics/sections/{id}/offerings", {}),
    "academics/teaching/<uuid:pk>:end": ("teaching", "/api/v1/academics/teaching/{id}:end", {}),
    r"^timetable/versions/(?P<pk>[0-9a-f-]{36}):(?P<command>publish|copy)$": (
        "version",
        "/api/v1/timetable/versions/{id}:publish",
        {},
    ),
    r"^students/students/(?P<pk>[0-9a-f-]{36}):(?P<command>withdraw|enroll|invite-login)$": (
        "student",
        "/api/v1/students/students/{id}:withdraw",
        {"reason": "x"},
    ),
    "students/students/<uuid:pk>/guardians": (
        "student",
        "/api/v1/students/students/{id}/guardians",
        {"first_name": "X"},
    ),
    "students/guardian-links/<uuid:pk>": (
        "link",
        "/api/v1/students/guardian-links/{id}",
        {"is_primary": True},
        "patch",
    ),
    "students/guardian-links/<uuid:pk>:remove": ("link", "/api/v1/students/guardian-links/{id}:remove", {}),
    "students/guardians/<uuid:pk>:invite-login": ("guardian", "/api/v1/students/guardians/{id}:invite-login", {}),
    r"^students/transfers/(?P<pk>[0-9a-f-]{36}):(?P<decision>approve|reject)$": (
        "transfer",
        "/api/v1/students/transfers/{id}:approve",
        {},
    ),
    r"^admissions/cycles/(?P<pk>[0-9a-f-]{36}):(?P<status>open|closed|draft)$": (
        "cycle",
        "/api/v1/admissions/cycles/{id}:closed",
        {},
    ),
    r"^admissions/applications/(?P<pk>[0-9a-f-]{36}):(?P<action>review|offer|accept|reject|withdraw|enroll)$": (
        "application",
        "/api/v1/admissions/applications/{id}:review",
        {},
    ),
    "timetable/versions/<uuid:pk>/slots": ("version", "/api/v1/timetable/versions/{id}/slots", {"slots": []}, "put"),
}
# Endpoints without object ids: covered by dedicated tests (named here for the coverage meta-test).
NON_ID_ENDPOINTS = {
    "comms/announcements": "tests/test_comms_docs_lms.py::test_announcements_are_tenant_and_recipient_scoped",
    "comms/announcements:preview": "tests/test_comms_docs_lms.py::test_announcements_are_tenant_and_recipient_scoped",
    "comms/announcements/<uuid:pk>": "tests/test_comms_docs_lms.py::test_announcements_are_tenant_and_recipient_scoped",
    "documents": "tests/test_comms_docs_lms.py::test_documents_reach_staff_or_everyone_in_scope",
    "documents/<uuid:pk>:archive": "tests/test_comms_docs_lms.py::test_documents_reach_staff_or_everyone_in_scope",
    "lms/courses": "tests/test_comms_docs_lms.py::test_lms_is_scoped_to_the_section_and_tenant",
    "lms/offerings/<uuid:pk>/items": "tests/test_comms_docs_lms.py::test_lms_is_scoped_to_the_section_and_tenant",
    "lms/offerings/<uuid:pk>/progress": "tests/test_comms_docs_lms.py::test_lms_is_scoped_to_the_section_and_tenant",
    "lms/items/<uuid:pk>": "tests/test_comms_docs_lms.py::test_lms_is_scoped_to_the_section_and_tenant",
    "lms/items/<uuid:pk>:complete": "tests/test_comms_docs_lms.py::test_lms_is_scoped_to_the_section_and_tenant",
    "leave/types": "tests/test_leave_hr.py::test_separation_of_duties_and_scope",
    "leave/balances": "tests/test_leave_hr.py::test_separation_of_duties_and_scope",
    "leave/requests": "tests/test_leave_hr.py::test_separation_of_duties_and_scope",
    "^leave/requests/(?P<pk>[0-9a-f-]{36}):(?P<action>approve|reject|cancel)$": "tests/test_leave_hr.py::test_separation_of_duties_and_scope",
    "^hr/attendance:check-(?P<direction>in|out)$": "tests/test_leave_hr.py::test_staff_check_in_out_and_day_register",
    "hr/attendance/me": "tests/test_leave_hr.py::test_staff_check_in_out_and_day_register",
    "hr/attendance/day": "tests/test_leave_hr.py::test_staff_check_in_out_and_day_register",
    "attendance/register": "tests/test_attendance.py::test_other_tenants_sections_are_invisible",
    "attendance/sync": "tests/test_attendance.py::test_other_tenants_sections_are_invisible",
    "attendance/sections/<uuid:pk>/summary": "tests/test_attendance.py::test_other_tenants_sections_are_invisible",
    "attendance/students/<uuid:pk>/summary": "tests/test_attendance.py::test_other_tenants_sections_are_invisible",
    "attendance/my-classes": "tests/test_attendance.py::test_my_classes_lists_what_the_teacher_can_take",
    "files": "tests/test_files_delivery.py::test_upload_and_download_by_uploader_only",
    "files/<uuid:pk>": "tests/test_files_delivery.py::test_upload_and_download_by_uploader_only",
    "files/<uuid:pk>/content": "tests/test_files_delivery.py::test_upload_and_download_by_uploader_only",
    "me/devices": "tests/test_files_delivery.py::test_push_tokens_register_per_member_and_move_between_members",
    "me/devices:remove": "tests/test_files_delivery.py::test_push_tokens_register_per_member_and_move_between_members",
    "me/notifications": "tests/test_account_notify_search.py::test_notifications_reach_only_permitted_members_of_the_tenant",
    "me/notifications:read": "tests/test_account_notify_search.py::test_marking_read_only_touches_your_own_notifications",
    "search": "tests/test_account_notify_search.py::test_search_is_tenant_and_scope_filtered",
    "students/stats": "tests/test_account_notify_search.py::test_student_stats_are_scoped_like_the_list",
    "admissions/stats": "tests/test_account_notify_search.py::test_application_stats_are_scoped",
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
    "academics/me/teaching": "own teaching only (tests/test_academics.py::test_teacher_scopes_are_derived)",
    "timetable/me": "own lessons only (tests/test_academics.py::test_teacher_sees_only_own_lessons)",
    "academics/templates": "static catalog (no tenant data)",
    "academics/teachers": "test_teacher_directory_is_tenant_scoped",
    "students/promotions": "tests/test_people.py::test_promotion_rejects_other_tenant_sections",
    r"^students/imports:(?P<mode>preview|commit)$": "tests/test_people.py::test_import_cannot_target_other_tenants",
    "students/me": "own records only (tests/test_people.py::test_guardian_sees_all_and_only_their_children)",
    "public/admissions/<slug:slug>": "public: tenant from slug (tests/test_people.py::test_public_admissions)",
    "public/admissions/<slug:slug>/cycles/<uuid:cycle_id>/applications": "tests/test_people.py::test_public_admissions",
    "academics/templates:apply": "tests/test_academics.py::test_templates_configure_three_reference_institutes",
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
    # The attacker's tenant has the same modules enabled, so requests pass the module gate and reach the lookup.
    from yadunex.platform_core.modules import services as modules

    with tenant_context(world.a.id, user_id=world.a_admin.id):
        for code in ("timetable", "admissions", "faculty", "staff"):
            modules.enable(code, with_dependencies=True)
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
        r = getattr(client, method)(url, {"name": "pwned"}, format="json") if method != "delete" else client.delete(url)
        assert r.status_code == 404, f"{resource}: {method.upper()} {r.status_code}"
    listed = client.get(list_url, {"page_size": 200}).data["data"]
    assert objs[resource] not in {str(x["id"]) for x in listed}


@pytest.mark.parametrize("route", sorted(COMMANDS))
def test_commands_on_other_tenant_objects_return_404(attack, route):
    world, objs, client = attack
    resource, url, body, *method = COMMANDS[route]
    r = getattr(client, method[0] if method else "post")(url.format(id=objs[resource]), body, format="json")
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


def test_teacher_directory_is_tenant_scoped(world):
    from tests.conftest import academic_setup

    academic_setup(world.b, world.b_admin)
    academic_setup(world.a, world.a_admin)
    names = {
        t["display_name"]
        for t in client_for(world.a_admin, institute_id=world.a.id).get("/api/v1/academics/teachers").data["data"]
    }
    assert "teacher" in names and len(names) >= 1
    b_ids = {
        t["membership_id"]
        for t in client_for(world.b_admin, institute_id=world.b.id).get("/api/v1/academics/teachers").data["data"]
    }
    a_ids = {
        t["membership_id"]
        for t in client_for(world.a_admin, institute_id=world.a.id).get("/api/v1/academics/teachers").data["data"]
    }
    assert not (a_ids & b_ids)
