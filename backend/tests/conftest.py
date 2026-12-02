"""Test harness. The test database is created and migrated by `yadunex_owner`; every test then runs as
`yadunex_app` (NOBYPASSRLS, not table owner) — i.e. PostgreSQL row-level security is really enforced."""

import re

import psycopg
import pyotp
import pytest
from django.conf import settings
from django.core import mail
from django.core.management import call_command
from django.db import connections
from rest_framework.test import APIClient

from yadunex.platform_core.common.dbsetup import grant_app_privileges

TEST_DB = "test_yadunex"
PASSWORD = "Correct-Horse-42!"


def _owner_conn(dbname: str):
    o = settings.DATABASES["owner"]
    return psycopg.connect(
        host=o["HOST"], port=o["PORT"], user=o["USER"], password=o["PASSWORD"], dbname=dbname, autocommit=True
    )


@pytest.fixture(scope="session")
def django_db_setup(django_db_blocker):
    with django_db_blocker.unblock():
        for alias in ("default", "owner"):
            connections[alias].close()
            connections[alias].settings_dict["NAME"] = TEST_DB
        with _owner_conn("postgres") as conn:
            conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
            conn.execute(f"CREATE DATABASE {TEST_DB}")
        with _owner_conn(TEST_DB) as conn:
            grant_app_privileges(
                conn.cursor(), settings.DATABASES["owner"]["USER"], settings.DATABASES["default"]["USER"]
            )
        call_command("migrate", database="owner", verbosity=0)
    yield
    with django_db_blocker.unblock():
        for alias in ("default", "owner"):
            connections[alias].close()
        with _owner_conn("postgres") as conn:
            conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")


@pytest.fixture(autouse=True)
def _clear_cache():
    from django.core.cache import cache

    cache.clear()


# --- helpers ------------------------------------------------------------------------------------
class World:
    """Two tenants (A with campuses A1/A2, B with campus B1), their admins and a user in both."""


def make_platform_admin(email="root@platform.test", role="super_admin"):
    from yadunex.platform_core.identity.models import PlatformStaff, User

    user = User.objects.create_user(email=email, password=PASSWORD)
    PlatformStaff.objects.create(user=user, role=role)
    return user


def token_for(user, *, institute_id=None, amr=("pwd",)):
    from yadunex.platform_core.identity import services

    return services.start_session(user, amr=list(amr), institute_id=institute_id)


def client_for(user=None, *, institute_id=None, amr=("pwd",), tokens=None, host=None) -> APIClient:
    client = APIClient(HTTP_HOST=host) if host else APIClient()
    tokens = tokens or token_for(user, institute_id=institute_id, amr=amr)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access_token']}")
    client.tokens = tokens
    return client


def invite_token_from_outbox(email: str) -> str:
    for message in reversed(mail.outbox):
        if email in message.to:
            return re.search(r"token=([^\s]+)", message.body).group(1)
    raise AssertionError(f"No invitation mail for {email}")


def onboard(platform_admin, slug, admin_email, campuses, capture):
    from yadunex.platform_core.tenancy.services import accept_invitation, onboard_institute

    with capture(execute=True):
        institute, _ = onboard_institute(
            data={
                "slug": slug,
                "legal_name": f"{slug} Trust",
                "display_name": slug.title(),
                "institute_type": "school",
                "campuses": [{"code": c, "name": f"{c} Campus"} for c in campuses],
                "admin": {"email": admin_email, "first_name": "Admin"},
                "plan_code": "professional",
            },
            actor_user_id=platform_admin.id,
        )
    user, _ = accept_invitation(token=invite_token_from_outbox(admin_email), password=PASSWORD)
    return institute, user


def invite(
    institute,
    inviter_user,
    email,
    *,
    member_type="staff",
    role_code=None,
    scope_type="institute",
    scope_campus_code=None,
    capture=None,
):
    """Invite + accept, inside the institute's context, as trusted test setup (no RBAC on the inviter)."""
    from yadunex.platform_core.common.context import tenant_context
    from yadunex.platform_core.rbac import services as rbac
    from yadunex.platform_core.rbac.models import Role
    from yadunex.platform_core.tenancy.models import Campus
    from yadunex.platform_core.tenancy.services import accept_invitation, create_invitation

    with tenant_context(institute.id, user_id=inviter_user.id):
        membership, raw = create_invitation(
            email=email,
            first_name=email.split("@")[0],
            last_name="",
            member_type=member_type,
            invited_by=inviter_user.id,
        )
        if role_code:
            scope_id = Campus.objects.get(code=scope_campus_code).id if scope_campus_code else None
            rbac.assign_role(
                membership=membership,
                role=Role.objects.get(code=role_code),
                scope_type=scope_type,
                scope_id=scope_id,
                actor=None,
            )
    user, membership = accept_invitation(token=raw, password=PASSWORD)
    return user, membership


def campus_id(institute, code):
    from yadunex.platform_core.common.context import tenant_context
    from yadunex.platform_core.tenancy.models import Campus

    with tenant_context(institute.id):
        return Campus.objects.get(code=code).id


@pytest.fixture
def world(db, django_capture_on_commit_callbacks):
    w = World()
    w.root = make_platform_admin()
    w.a, w.a_admin = onboard(w.root, "alpha", "admin@alpha.test", ["A1", "A2"], django_capture_on_commit_callbacks)
    w.b, w.b_admin = onboard(w.root, "bravo", "admin@bravo.test", ["B1"], django_capture_on_commit_callbacks)
    # One person, two institutes: Institute Admin in B, campus-A1 admin in A.
    w.shared, _ = invite(
        w.a, w.a_admin, "admin@bravo.test", role_code="campus_admin", scope_type="campus", scope_campus_code="A1"
    )
    w.a1 = campus_id(w.a, "A1")
    w.a2 = campus_id(w.a, "A2")
    w.b1 = campus_id(w.b, "B1")
    return w


@pytest.fixture
def totp_now():
    def _code(secret):
        return pyotp.TOTP(secret).now()

    return _code


def academic_setup(institute, admin_user, template="k12"):
    """Apply an institute template and add one teacher + timetable to it (trusted test setup)."""
    from yadunex.modules.academics import services as academics
    from yadunex.modules.academics.models import Section, SubjectOffering
    from yadunex.modules.academics.templates import apply_template
    from yadunex.modules.timetable import services as timetable
    from yadunex.modules.timetable.models import PeriodTemplate
    from yadunex.platform_core.common.context import tenant_context

    with tenant_context(institute.id, user_id=admin_user.id):
        apply_template(template)
    teacher, teacher_m = invite(institute, admin_user, f"teacher@{institute.slug}.test", member_type="faculty")
    with tenant_context(institute.id, user_id=admin_user.id):
        section = Section.objects.order_by("name").first()
        room = academics.create_room(campus_id=section.campus_id, code="R101", name="Room 101", capacity=40)
        offering = SubjectOffering.objects.filter(section=section).order_by("subject__code").first()
        ta = academics.assign_teacher(offering, membership_id=teacher_m.id)
        bell = PeriodTemplate.objects.get(campus_id=section.campus_id)
        version = timetable.create_version(
            campus_id=section.campus_id,
            academic_year_id=section.academic_year_id,
            period_template_id=bell.id,
            name="Main timetable",
        )
        first_period = bell.periods.filter(is_break=False).first()
        timetable.save_slots(
            version,
            [
                {
                    "day_of_week": 1,
                    "period_id": first_period.id,
                    "section_id": section.id,
                    "offering_id": offering.id,
                    "room_id": room.id,
                }
            ],
        )
    return {
        "section": section,
        "offering": offering,
        "room": room,
        "teacher": teacher,
        "teacher_m": teacher_m,
        "ta": ta,
        "bell": bell,
        "version": version,
        "period": first_period,
    }
