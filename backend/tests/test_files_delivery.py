"""Files core (upload validation, access, quota, download safety) and notify delivery (channels, quotas, log)."""

import io

import pytest
from django.core import mail
from rest_framework.test import APIClient

from tests.conftest import client_for, invite, people_setup
from yadunex.platform_core.common.context import tenant_context

pytestmark = pytest.mark.django_db

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n"


def upload(client, data, name, purpose="attachment"):
    f = io.BytesIO(data)
    f.name = name
    return client.post("/api/v1/files", {"file": f, "purpose": purpose}, format="multipart")


# --- files -----------------------------------------------------------------------------------------------
def test_upload_and_download_by_uploader_only(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    r = upload(admin, PNG, "photo.PNG")
    assert r.status_code == 201, r.data
    assert r.data["content_type"] == "image/png" and r.data["size"] == len(PNG)
    content = admin.get(f"/api/v1/files/{r.data['id']}/content")
    assert content.status_code == 200
    assert b"".join(content.streaming_content) == PNG
    assert content["X-Content-Type-Options"] == "nosniff"
    assert content["Content-Security-Policy"].startswith("sandbox")
    assert content["Content-Disposition"].startswith("attachment;")
    inline = admin.get(f"/api/v1/files/{r.data['id']}/content", {"disposition": "inline"})
    assert inline["Content-Disposition"].startswith("inline;")

    # Unattached uploads belong to their uploader: another member, or another institute, sees nothing.
    colleague, _ = invite(world.a, world.a_admin, "colleague@alpha.test")
    assert (
        client_for(colleague, institute_id=world.a.id).get(f"/api/v1/files/{r.data['id']}/content").status_code == 404
    )
    assert client_for(world.b_admin, institute_id=world.b.id).get(f"/api/v1/files/{r.data['id']}").status_code == 404


@pytest.mark.parametrize(
    ("data", "name"),
    [
        (b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "logo.svg"),
        (b"<html><script>alert(1)</script></html>", "notes.txt"),  # HTML wearing a .txt name
        (b"MZ\x90\x00" + b"\x00" * 32, "setup.pdf"),  # an executable wearing a .pdf name
        (PNG, "photo.exe"),
        (b"", "empty.txt"),
    ],
)
def test_active_or_disguised_content_is_refused(world, data, name):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    r = upload(admin, data, name)
    assert r.status_code == 422, (name, r.data)


def test_type_comes_from_the_bytes_and_must_match_the_name(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    assert upload(admin, PNG, "really-a-png.jpg").status_code == 422
    r = upload(admin, b"\xff\xd8\xff\xe0" + b"\x00" * 32, "photo.JPEG")
    assert r.status_code == 201 and r.data["content_type"] == "image/jpeg"


def test_per_purpose_size_cap_and_unknown_purpose(world, settings):
    settings.YX_FILES = {**settings.YX_FILES, "MAX_BYTES": {**settings.YX_FILES["MAX_BYTES"], "attachment": 100}}
    admin = client_for(world.a_admin, institute_id=world.a.id)
    assert upload(admin, PDF + b"x" * 200, "big.pdf").status_code == 422
    assert upload(admin, PDF, "ok.pdf").status_code == 201
    assert upload(admin, PDF, "ok.pdf", purpose="anything").status_code == 422


def test_storage_quota_is_enforced(world, monkeypatch):
    from yadunex.platform_core.billing import entitlements
    from yadunex.platform_core.files import services

    real = entitlements.value
    monkeypatch.setattr(services, "GB", 100)  # shrink a GB so the test needs no gigabytes
    monkeypatch.setattr(entitlements, "value", lambda code, t: 1 if code == "limit:storage_gb" else real(code, t))
    admin = client_for(world.a_admin, institute_id=world.a.id)
    assert upload(admin, PDF, "a.pdf").status_code == 201  # 29 bytes of 100
    assert upload(admin, PDF + b"x" * 80, "b.pdf").status_code == 409
    usage = admin.get("/api/v1/billing/subscription").data["usage"]
    assert next(u for u in usage if u["feature"] == "limit:storage_gb")["used"] == 0.29


def test_claim_is_uploader_only_and_owner_decides_access(world):
    from yadunex.platform_core.files import registry, services
    from yadunex.platform_core.files.models import StoredFile

    admin = client_for(world.a_admin, institute_id=world.a.id)
    fid = upload(admin, PDF, "circular.pdf", purpose="document").data["id"]
    colleague, membership = invite(world.a, world.a_admin, "c2@alpha.test")
    with tenant_context(world.a.id, user_id=colleague.id, membership_id=membership.id):
        with pytest.raises(Exception):  # noqa: B017 - NotFound: not the uploader
            services.claim(fid, owner_type="test.thing", owner_id=membership.id)
    registry.register_reader("test.thing", lambda authz, ctx, f: True)
    with tenant_context(world.a.id):
        f = StoredFile.objects.get(id=fid)
        f.owner_type, f.owner_id = "test.thing", membership.id
        f.save()
    assert client_for(colleague, institute_id=world.a.id).get(f"/api/v1/files/{fid}/content").status_code == 200


def test_uploader_can_delete_unattached_file(world):
    admin = client_for(world.a_admin, institute_id=world.a.id)
    fid = upload(admin, PDF, "draft.pdf").data["id"]
    assert admin.delete(f"/api/v1/files/{fid}").status_code == 204
    assert admin.get(f"/api/v1/files/{fid}").status_code == 404


# --- delivery ----------------------------------------------------------------------------------------------
def _people(world):
    from yadunex.platform_core.tenancy.models import PersonProfile

    p = people_setup(world.a, world.a_admin)
    with tenant_context(world.a.id):
        guardian = PersonProfile.objects.get(id=p["guardian"].person_profile_id)
        guardian.phone = "+91 98765 43210"
        guardian.save()
        student = PersonProfile.objects.get(id=p["student"].person_profile_id)  # no email, no phone
    return p, guardian, student


def test_delivery_logs_every_attempt_and_counts_quota(world, django_capture_on_commit_callbacks):
    from yadunex.platform_core.billing import entitlements
    from yadunex.platform_core.notify import services as notify
    from yadunex.platform_core.notify.models import Delivery

    _, guardian, student = _people(world)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        before = entitlements.metered_usage(world.a.id)
        with django_capture_on_commit_callbacks(execute=True):
            report = notify.deliver([guardian, student], ["email", "sms"], kind="test", subject="Hello", body="Body")
        assert report == {"email": {"sent": 1, "no_address": 1}, "sms": {"sent": 1, "no_address": 1}}
        after = entitlements.metered_usage(world.a.id)
        assert after.get("metered:email_messages", 0) - before.get("metered:email_messages", 0) == 1
        assert after.get("metered:sms_messages", 0) - before.get("metered:sms_messages", 0) == 1
        assert Delivery.objects.filter(status="no_address").count() == 2
    assert any("Hello" in m.subject and guardian.email in m.to for m in mail.outbox)


def test_over_quota_sends_nothing(world, monkeypatch, django_capture_on_commit_callbacks):
    from django.db import transaction

    from yadunex.platform_core.billing import entitlements
    from yadunex.platform_core.common.errors import QuotaExhausted
    from yadunex.platform_core.notify import services as notify
    from yadunex.platform_core.notify.models import Delivery

    _, guardian, _ = _people(world)
    real = entitlements.value
    monkeypatch.setattr(entitlements, "value", lambda code, t: 0 if code == "metered:sms_messages" else real(code, t))
    outbox_before = len(mail.outbox)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        with pytest.raises(QuotaExhausted), transaction.atomic(), django_capture_on_commit_callbacks(execute=True):
            notify.deliver([guardian], ["email", "sms"], kind="test", subject="Hi", body="x")
        assert Delivery.objects.count() == 0
    assert len(mail.outbox) == outbox_before  # the email part didn't go out either


def test_estimate_reports_reach_and_fit(world):
    from yadunex.platform_core.notify import services as notify

    _, guardian, student = _people(world)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        est = notify.estimate([guardian, student], ["email", "sms", "push"])
    assert est["email"]["reachable"] == 1 and est["email"]["unreachable"] == 1
    assert est["push"]["reachable"] == 0 and est["push"]["fits"] is True


def test_push_tokens_register_per_member_and_move_between_members(world, django_capture_on_commit_callbacks):
    from yadunex.platform_core.notify import services as notify
    from yadunex.platform_core.notify.models import Delivery, DeviceToken
    from yadunex.platform_core.tenancy.models import PersonProfile

    admin = client_for(world.a_admin, institute_id=world.a.id)
    assert admin.post("/api/v1/me/devices", {"platform": "android", "token": "tok-1"}, format="json").status_code == 201
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        me = PersonProfile.objects.get(membership__user=world.a_admin)
        with django_capture_on_commit_callbacks(execute=True):
            assert notify.deliver([me], ["push"], kind="t", subject="S", body="B")["push"]["sent"] == 1
        assert Delivery.objects.get(channel="push").address == "tok-1"
    other, _ = invite(world.a, world.a_admin, "other@alpha.test")
    client_for(other, institute_id=world.a.id).post(
        "/api/v1/me/devices", {"platform": "android", "token": "tok-1"}, format="json"
    )
    with tenant_context(world.a.id):
        assert DeviceToken.objects.count() == 1  # the device moved to the member now signed in
    assert admin.post("/api/v1/me/devices:remove", {"token": "tok-1"}, format="json").data["removed"] == 0


def test_delivery_links_must_be_app_relative(world):
    from yadunex.platform_core.notify import services as notify

    with tenant_context(world.a.id), pytest.raises(ValueError):
        notify.deliver([], ["email"], kind="x", subject="s", body="b", link="https://evil.test")


def test_masking():
    from yadunex.platform_core.notify.services import mask

    assert mask("ravi@parents.test") == "r•••@parents.test"
    assert mask("+919876543210") == "•••3210"


def test_files_api_needs_a_member(world):
    assert APIClient().post("/api/v1/files", {}, format="multipart").status_code == 401


class _FailingSms:
    name = "failing"

    def send(self, phone, text):
        raise RuntimeError("gateway down")


@pytest.mark.django_db(transaction=True)
def test_a_batch_uses_one_worker_and_records_failures_under_rls(world, settings, monkeypatch):
    """Large sends must not spawn a thread per recipient; the worker updates the log inside the tenant context."""
    import threading

    from yadunex.platform_core.notify import providers
    from yadunex.platform_core.notify import services as notify
    from yadunex.platform_core.notify.models import Delivery
    from yadunex.platform_core.tenancy.models import PersonProfile

    p = people_setup(world.a, world.a_admin)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        PersonProfile.objects.filter(id=p["guardian"].person_profile_id).update(phone="+919876543210")
        guardian = PersonProfile.objects.get(id=p["guardian"].person_profile_id)
        others = [PersonProfile.objects.create(first_name=f"P{i}", email=f"p{i}@x.test") for i in range(30)]
    settings.YX_MAIL_DETACHED = True
    monkeypatch.setattr(providers, "sms", lambda: _FailingSms())
    workers = []
    real_thread = threading.Thread

    def spy(*args, **kwargs):
        t = real_thread(*args, **kwargs)
        if kwargs.get("name") == "yx-deliver":
            workers.append(t)
        return t

    monkeypatch.setattr(threading, "Thread", spy)
    with tenant_context(world.a.id, user_id=world.a_admin.id):
        report = notify.deliver([guardian, *others], ["email", "sms"], kind="t", subject="S", body="B")
    assert report["email"]["sent"] == 31
    assert len(workers) == 1  # one worker for 31 emails + 1 SMS, not one thread each
    workers[0].join(timeout=10)
    with tenant_context(world.a.id):
        failed = Delivery.objects.get(channel="sms", address__startswith="+")
        assert failed.status == "failed" and "gateway down" in failed.error
        assert Delivery.objects.filter(channel="email", status="sent").count() == 31
    sent_mail = [m for m in mail.outbox if m.subject == "S"]
    assert len(sent_mail) == 31
