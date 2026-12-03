"""Account self-service (password reset/change, profile, preferences), in-app notifications and global search."""

import re
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from tests.conftest import PASSWORD, client_for, invite, people_setup
from yadunex.platform_core.common.context import tenant_context

pytestmark = pytest.mark.django_db
NEW_PASSWORD = "Brand-New-Passphrase-42"


def login(identifier, password):
    return APIClient().post("/api/v1/auth/login", {"identifier": identifier, "password": password}, format="json")


def reset_token(email):
    for message in reversed(mail.outbox):
        if email in message.to and "Reset your YADUNEX password" in message.subject:
            return re.search(r"reset-password\?token=([^\s]+)", message.body).group(1)
    raise AssertionError(f"no reset mail for {email}")


def forgot(identifier, capture):
    with capture(execute=True):
        return APIClient().post("/api/v1/auth/password/forgot", {"identifier": identifier}, format="json")


# --- password reset ---------------------------------------------------------------------------------------
@pytest.mark.req("FR-IAM-009")
def test_password_reset_end_to_end(world, django_capture_on_commit_callbacks):
    phone = client_for(world.a_admin)  # an existing session elsewhere
    assert forgot("ADMIN@alpha.test", django_capture_on_commit_callbacks).status_code == 202
    token = reset_token("admin@alpha.test")

    weak = APIClient().post("/api/v1/auth/password/reset", {"token": token, "password": "123"}, format="json")
    assert weak.status_code == 422  # validators apply; the token is not consumed
    ok = APIClient().post("/api/v1/auth/password/reset", {"token": token, "password": NEW_PASSWORD}, format="json")
    assert ok.status_code == 200

    assert login("admin@alpha.test", PASSWORD).status_code == 401
    assert login("admin@alpha.test", NEW_PASSWORD).status_code == 200
    assert phone.get("/api/v1/me/context").status_code == 401  # every old session is revoked
    again = APIClient().post("/api/v1/auth/password/reset", {"token": token, "password": NEW_PASSWORD}, format="json")
    assert again.status_code == 404  # single use


def test_forgot_password_never_reveals_whether_an_account_exists(world, django_capture_on_commit_callbacks):
    known = forgot("admin@alpha.test", django_capture_on_commit_callbacks)
    unknown = forgot("nobody@nowhere.test", django_capture_on_commit_callbacks)
    assert known.status_code == unknown.status_code == 202
    assert known.data == unknown.data
    assert not any("nobody@nowhere.test" in m.to for m in mail.outbox)


def test_only_the_newest_reset_link_works_and_links_expire(world, django_capture_on_commit_callbacks):
    from yadunex.platform_core.identity.models import PasswordResetToken

    forgot("admin@alpha.test", django_capture_on_commit_callbacks)
    first = reset_token("admin@alpha.test")
    PasswordResetToken.objects.update(created_at=timezone.now() - timedelta(minutes=2))  # past the cooldown
    forgot("admin@alpha.test", django_capture_on_commit_callbacks)
    second = reset_token("admin@alpha.test")
    assert second != first
    url = "/api/v1/auth/password/reset"
    assert APIClient().post(url, {"token": first, "password": NEW_PASSWORD}, format="json").status_code == 404
    PasswordResetToken.objects.filter(used_at__isnull=True).update(expires_at=timezone.now() - timedelta(minutes=1))
    assert APIClient().post(url, {"token": second, "password": NEW_PASSWORD}, format="json").status_code == 404
    assert APIClient().post(url, {"token": "garbage", "password": NEW_PASSWORD}, format="json").status_code == 404


def test_reset_requests_for_one_account_are_rate_limited(world, django_capture_on_commit_callbacks):
    """Many IPs can't flood one inbox: one email per account per cooldown, with the same 202 every time."""
    sent = lambda: sum("Reset your YADUNEX password" in m.subject for m in mail.outbox)  # noqa: E731
    first = forgot("admin@alpha.test", django_capture_on_commit_callbacks)
    again = forgot("admin@alpha.test", django_capture_on_commit_callbacks)
    assert first.status_code == again.status_code == 202 and first.data == again.data
    assert sent() == 1


def test_reset_mail_is_sent_off_the_request_thread(world, settings, monkeypatch, django_capture_on_commit_callbacks):
    """A synchronous SMTP call only for real accounts would let response time reveal which accounts exist."""
    from yadunex.platform_core.common import mail as yx_mail

    settings.YX_MAIL_DETACHED = True
    started = []

    class FakeThread:
        def __init__(self, target, name, daemon):
            assert daemon
            started.append(target)

        def start(self):
            pass

    monkeypatch.setattr(yx_mail.threading, "Thread", FakeThread)
    assert forgot("admin@alpha.test", django_capture_on_commit_callbacks).status_code == 202
    resets = lambda: [m for m in mail.outbox if "Reset your YADUNEX password" in m.subject]  # noqa: E731
    assert len(started) == 1 and not resets()  # handed to a thread, not sent inline
    started[0]()
    assert reset_token("admin@alpha.test")


# --- change password, profile, preferences -----------------------------------------------------------------
def test_change_password_signs_out_other_devices_only(world):
    here = client_for(world.a_admin, institute_id=world.a.id)
    elsewhere = client_for(world.a_admin, institute_id=world.a.id)
    url = "/api/v1/me/password"
    wrong = here.post(url, {"current_password": "nope", "new_password": NEW_PASSWORD}, format="json")
    assert wrong.status_code == 422 and wrong.data["errors"][0]["field"] == "current_password"
    same = here.post(url, {"current_password": PASSWORD, "new_password": PASSWORD}, format="json")
    assert same.status_code == 422
    ok = here.post(url, {"current_password": PASSWORD, "new_password": NEW_PASSWORD}, format="json")
    assert ok.status_code == 200
    assert here.get("/api/v1/me/context").status_code == 200
    assert elsewhere.get("/api/v1/me/context").status_code == 401
    assert login("admin@alpha.test", NEW_PASSWORD).status_code == 200


def test_profile_and_preferences(world):
    client = client_for(world.a_admin, institute_id=world.a.id)
    r = client.patch(
        "/api/v1/me/profile",
        {"first_name": "Priya", "last_name": "Sharma", "preferences": {"theme": "dark"}},
        format="json",
    )
    assert r.status_code == 200, r.data
    assert r.data["profile"]["display_name"] == "Priya Sharma"
    assert r.data["preferences"] == {"theme": "dark"}
    assert client.get("/api/v1/me/context").data["user"]["preferences"]["theme"] == "dark"
    bad = client.patch("/api/v1/me/profile", {"preferences": {"theme": "neon", "evil": 1}}, format="json")
    assert bad.status_code == 422 and {e["field"] for e in bad.data["errors"]} == {
        "preferences.theme",
        "preferences.evil",
    }
    blank = client.patch("/api/v1/me/profile", {"first_name": "  "}, format="json")
    assert blank.status_code in (400, 422)
    # The profile edited is this institute's: the same person's profile in B is untouched.
    with tenant_context(world.b.id):
        from yadunex.platform_core.tenancy.models import PersonProfile

        assert not PersonProfile.objects.filter(first_name="Priya").exists()


# --- notifications -----------------------------------------------------------------------------------------
def test_notifications_reach_only_permitted_members_of_the_tenant(world):
    """people_setup requests a transfer as the institute admin; approvers in A are told, nobody in B is."""
    people_setup(world.a, world.a_admin)
    people_setup(world.b, world.b_admin)
    approver = client_for(world.shared, institute_id=world.a.id)  # campus admin of A1
    inbox = approver.get("/api/v1/me/notifications").data
    kinds = [n["kind"] for n in inbox["data"]]
    assert "students.transfer.requested" in kinds
    assert inbox["unread"] >= 1
    assert all(n["link"].startswith("/") for n in inbox["data"])

    requester = client_for(world.a_admin, institute_id=world.a.id).get("/api/v1/me/notifications").data
    assert "students.transfer.requested" not in [n["kind"] for n in requester["data"]]  # separation of duties

    # The same person in institute B sees B's notifications only.
    in_b = client_for(world.shared, institute_id=world.b.id).get("/api/v1/me/notifications").data
    a_ids = {n["id"] for n in inbox["data"]}
    assert not a_ids & {n["id"] for n in in_b["data"]}

    # A member without the permission is not notified.
    teacher, _ = invite(world.a, world.a_admin, "plainstaff@alpha.test")
    assert client_for(teacher, institute_id=world.a.id).get("/api/v1/me/notifications").data["unread"] == 0


def test_marking_read_only_touches_your_own_notifications(world):
    people_setup(world.a, world.a_admin)
    approver = client_for(world.shared, institute_id=world.a.id)
    mine = [n["id"] for n in approver.get("/api/v1/me/notifications").data["data"]]
    other = client_for(world.a_admin, institute_id=world.a.id)
    other_ids = [n["id"] for n in other.get("/api/v1/me/notifications").data["data"]]
    # Trying to mark someone else's notifications read changes nothing.
    assert other.post("/api/v1/me/notifications:read", {"ids": mine}, format="json").data["updated"] == 0
    assert approver.get("/api/v1/me/notifications?unread=1").data["unread"] == len(mine)
    assert approver.post("/api/v1/me/notifications:read", {}, format="json").data["updated"] == len(mine)
    assert approver.get("/api/v1/me/notifications").data["unread"] == 0
    assert other_ids is not None


def test_transfer_decision_notifies_the_requester(world):
    p = people_setup(world.a, world.a_admin)
    approver = client_for(world.shared, institute_id=world.a.id)
    r = approver.post(f"/api/v1/students/transfers/{p['transfer'].id}:approve", {"note": "ok"}, format="json")
    assert r.status_code == 200, r.data
    kinds = [
        n["kind"]
        for n in client_for(world.a_admin, institute_id=world.a.id).get("/api/v1/me/notifications").data["data"]
    ]
    assert "students.transfer.approved" in kinds


def test_public_application_notifies_reviewers(world):
    p = people_setup(world.a, world.a_admin)
    with tenant_context(world.a.id):
        from yadunex.modules.admissions.models import AdmissionCycle

        AdmissionCycle.objects.filter(id=p["cycle"].id).update(public=True)
    r = APIClient().post(
        f"/api/v1/public/admissions/alpha/cycles/{p['cycle'].id}/applications",
        {"program_level_id": str(p["section"].program_level_id), "first_name": "Zoya", "email": "zoya@x.test"},
        format="json",
    )
    assert r.status_code == 201, r.data
    inbox = client_for(world.a_admin, institute_id=world.a.id).get("/api/v1/me/notifications").data["data"]
    assert any(n["kind"] == "admissions.application.submitted" and "Zoya" in n["title"] for n in inbox)


def test_notification_links_must_be_app_relative(world):
    from yadunex.platform_core.notify import services as notify

    with tenant_context(world.a.id), pytest.raises(ValueError):
        notify.notify([], kind="x", title="t", link="https://evil.test/")
    with tenant_context(world.a.id), pytest.raises(ValueError):
        notify.notify([], kind="x", title="t", link="//evil.test/")


# --- global search -----------------------------------------------------------------------------------------
def _titles(client, q):
    body = client.get("/api/v1/search", {"q": q}).data
    return {g["key"]: [r["title"] for r in g["results"]] for g in body["groups"]}


def test_search_is_tenant_and_scope_filtered(world):
    pa = people_setup(world.a, world.a_admin)
    people_setup(world.b, world.b_admin)  # B has its own "Aarav Mehta"
    admin = client_for(world.a_admin, institute_id=world.a.id)
    found = admin.get("/api/v1/search", {"q": "aarav meh"}).data
    [students] = [g for g in found["groups"] if g["key"] == "students"]
    assert [r["id"] for r in students["results"]] == [str(pa["student"].id)]
    assert students["results"][0]["url"] == f"/students/{pa['student'].id}"
    assert "Kabir" in str(_titles(admin, "kabir").get("applications"))  # people_setup's application
    assert _titles(admin, "a") == {}  # too short

    # A teacher sees only students of the classes they teach; a fresh student elsewhere is invisible.
    from yadunex.modules.students import services as students_services

    with tenant_context(world.a.id, user_id=world.a_admin.id):
        students_services.create_student(
            first_name="Aarav", last_name="Other", campus_id=pa["section"].campus_id, section_id=pa["other_section"].id
        )
    teacher = client_for(pa["teacher"], institute_id=world.a.id)
    assert _titles(teacher, "aarav").get("students") == ["Aarav Mehta"]
    assert "applications" not in _titles(teacher, "kabir")  # no admissions permission


def test_search_respects_module_enablement(world):
    people_setup(world.a, world.a_admin)
    admin = client_for(world.a_admin, institute_id=world.a.id)
    assert "applications" in _titles(admin, "kabir")
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        from yadunex.platform_core.modules import services as modules

        modules.disable("admissions")
    assert "applications" not in _titles(admin, "kabir")


# --- dashboard statistics & list ordering ---------------------------------------------------------------
def test_student_stats_are_scoped_like_the_list(world):
    pa = people_setup(world.a, world.a_admin)
    people_setup(world.b, world.b_admin)
    from yadunex.modules.students import services as students_services

    with tenant_context(world.a.id, user_id=world.a_admin.id):
        students_services.create_student(
            first_name="Other", campus_id=pa["section"].campus_id, section_id=pa["other_section"].id
        )
    admin = client_for(world.a_admin, institute_id=world.a.id).get("/api/v1/students/stats").data
    teacher = client_for(pa["teacher"], institute_id=world.a.id).get("/api/v1/students/stats").data
    assert admin["active"] == 2  # B's students never count
    assert teacher["active"] == 1  # only the class they teach
    assert sum(r["value"] for r in admin["by_level"]) == 2
    assert admin["admissions_by_month"][-1]["value"] >= 2
    outsider, _ = invite(world.a, world.a_admin, "nostudents@alpha.test")
    assert client_for(outsider, institute_id=world.a.id).get("/api/v1/students/stats").status_code == 403


def test_application_stats_are_scoped(world):
    people_setup(world.a, world.a_admin)
    people_setup(world.b, world.b_admin)
    a = client_for(world.a_admin, institute_id=world.a.id).get("/api/v1/admissions/stats").data
    assert a["by_status"] == {"submitted": 1} and a["awaiting_review"] == 1
    assert sum(w["value"] for w in a["received_by_week"]) == 1


def test_student_list_ordering_is_whitelisted(world):
    pa = people_setup(world.a, world.a_admin)
    from yadunex.modules.students import services as students_services

    with tenant_context(world.a.id, user_id=world.a_admin.id):
        students_services.create_student(
            first_name="Zara", campus_id=pa["section"].campus_id, section_id=pa["section"].id
        )
    admin = client_for(world.a_admin, institute_id=world.a.id)

    def names(o):
        return [
            s["profile"]["first_name"] for s in admin.get("/api/v1/students/students", {"ordering": o}).data["data"]
        ]

    assert names("name") == ["Aarav", "Zara"]
    assert names("-name") == ["Zara", "Aarav"]
    # Unknown or injected keys fall back to the default order instead of erroring or leaking columns.
    assert names("person_profile__date_of_birth") == ["Aarav", "Zara"]
