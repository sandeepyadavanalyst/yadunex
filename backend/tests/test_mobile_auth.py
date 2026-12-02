"""Native-app (bearer token) sign-in, MFA and institute switching: the P5 mobile exit criterion."""

import time

import pyotp
import pytest
from rest_framework.test import APIClient

from tests.conftest import PASSWORD, client_for

pytestmark = pytest.mark.django_db


def mobile_login(identifier, **extra):
    body = {"identifier": identifier, "password": PASSWORD, "client_type": "android", "device_name": "Pixel 9", **extra}
    return APIClient().post("/api/v1/auth/login", body, format="json")


def bearer(access):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return c


def test_mobile_session_is_labelled_and_reports_the_app_floor(world, settings):
    settings.YX_AUTH = {**settings.YX_AUTH, "MIN_APP_VERSION": "1.2.0"}
    r = mobile_login("admin@bravo.test")
    assert r.status_code == 200, r.data
    client = bearer(r.data["access_token"])
    ctx = client.get("/api/v1/me/context").data
    assert ctx["client"] == {"type": "android", "min_app_version": "1.2.0"}
    sessions = client.get("/api/v1/me/sessions").data["data"]
    current = next(s for s in sessions if s["current"])
    assert (current["client_type"], current["device_name"]) == ("android", "Pixel 9")


def test_unknown_client_type_is_rejected(world):
    assert mobile_login("admin@bravo.test", client_type="desktop-hack").status_code == 422


def test_mobile_mfa_issues_no_tokens_before_the_second_factor(world, totp_now):
    owner = client_for(world.a_admin)
    secret = owner.post("/api/v1/me/mfa/totp:enroll").data["secret"]
    assert owner.post("/api/v1/me/mfa/totp:confirm", {"code": totp_now(secret)}, format="json").status_code == 200

    r = mobile_login("admin@alpha.test")
    assert r.data["mfa_required"] is True
    assert "access_token" not in r.data and "refresh_token" not in r.data
    # The challenge token is not an access token.
    assert bearer(r.data["mfa_token"]).get("/api/v1/me/context").status_code == 401
    bad = APIClient().post(
        "/api/v1/auth/mfa/verify",
        {"mfa_token": r.data["mfa_token"], "code": "000000", "client_type": "ios"},
        format="json",
    )
    assert bad.status_code == 401
    ok = APIClient().post(
        "/api/v1/auth/mfa/verify",
        # Next time-step: the current code was spent confirming enrolment (replay protection).
        {
            "mfa_token": r.data["mfa_token"],
            "code": pyotp.TOTP(secret).at(time.time() + 30),
            "client_type": "ios",
            "device_name": "iPhone",
        },
        format="json",
    )
    assert ok.status_code == 200 and ok.data["access_token"]
    assert bearer(ok.data["access_token"]).get("/api/v1/me/context").data["client"]["type"] == "ios"


def test_switch_invalidates_the_previous_tokens(world):
    r = mobile_login("admin@bravo.test")
    old_access, old_refresh = r.data["access_token"], r.data["refresh_token"]
    switched = bearer(old_access).post(
        "/api/v1/auth/switch-institute", {"institute_id": str(world.b.id)}, format="json"
    )
    assert switched.status_code == 200
    assert switched.data["institute_id"] == str(world.b.id)

    # The pre-switch access token no longer matches the session's institute.
    assert bearer(old_access).get("/api/v1/me/context").status_code == 401
    ctx = bearer(switched.data["access_token"]).get("/api/v1/me/context").data
    assert ctx["institute"]["slug"] == "bravo"

    # Replaying the pre-switch refresh token is treated as theft: the session is revoked.
    assert APIClient().post("/api/v1/auth/refresh", {"refresh_token": old_refresh}, format="json").status_code == 401
    assert bearer(switched.data["access_token"]).get("/api/v1/me/context").status_code == 401


def test_switch_to_a_non_member_institute_is_a_404_and_keeps_the_session(world):
    r = mobile_login("admin@alpha.test")
    client = bearer(r.data["access_token"])
    denied = client.post("/api/v1/auth/switch-institute", {"institute_id": str(world.b.id)}, format="json")
    assert denied.status_code == 404
    assert client.get("/api/v1/me/context").status_code == 200


def test_tokens_from_one_institute_cannot_read_another(world):
    r = mobile_login("admin@bravo.test", institute_id=str(world.a.id))
    client = bearer(r.data["access_token"])
    # Campus-scoped in A: only A1 is visible; B's campuses never are.
    ids = {c["id"] for c in client.get("/api/v1/campuses").data["data"]}
    assert ids == {str(world.a1)}
    assert str(world.b1) not in ids


def test_revoking_the_phone_from_the_web_kills_its_refresh_token(world):
    phone = mobile_login("admin@bravo.test")
    web = client_for(world.shared)
    sessions = web.get("/api/v1/me/sessions").data["data"]
    phone_session = next(s for s in sessions if s["device_name"] == "Pixel 9")
    assert web.post(f"/api/v1/me/sessions/{phone_session['id']}:revoke").status_code == 204
    assert bearer(phone.data["access_token"]).get("/api/v1/me/context").status_code == 401
    refresh = APIClient().post("/api/v1/auth/refresh", {"refresh_token": phone.data["refresh_token"]}, format="json")
    assert refresh.status_code == 401
