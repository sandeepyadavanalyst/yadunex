import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from tests.conftest import PASSWORD, client_for

pytestmark = pytest.mark.django_db


def login(identifier, password=PASSWORD, **extra):
    return APIClient().post(
        "/api/v1/auth/login", {"identifier": identifier, "password": password, **extra}, format="json"
    )


def test_login_lists_only_own_memberships(world):
    r = login("admin@bravo.test")
    assert r.status_code == 200, r.data
    names = sorted(m["slug"] for m in r.data["memberships"])
    assert names == ["alpha", "bravo"]
    assert r.data["institute_id"] is None


def test_login_errors_are_uniform_and_use_problem_details(world):
    unknown = login("nobody@nowhere.test")
    wrong = login("admin@alpha.test", "wrong-password-123")
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.data["code"] == wrong.data["code"] == "INVALID_CREDENTIALS"
    assert unknown["Content-Type"] == "application/problem+json"
    assert "request_id" in wrong.data


@pytest.mark.req("FR-IAM-008")
def test_lockout_after_repeated_failures(world):
    for _ in range(5):
        assert login("admin@alpha.test", "wrong-password-123").status_code == 401
    world.a_admin.refresh_from_db()
    assert world.a_admin.locked_until and world.a_admin.locked_until > timezone.now()
    assert login("admin@alpha.test").status_code == 401  # correct password is refused while locked


def test_login_directly_into_an_institute(world):
    r = login("admin@alpha.test", institute_id=str(world.a.id))
    assert r.data["institute_id"] == str(world.a.id)
    r = login("admin@alpha.test", institute_id=str(world.b.id))
    assert r.status_code == 404  # not a member → no existence oracle


@pytest.mark.req("FR-IAM-007")
def test_switch_institute_only_to_active_memberships(world):
    client = client_for(world.shared)
    r = client.post("/api/v1/auth/switch-institute", {"institute_id": str(world.a.id)}, format="json")
    assert r.status_code == 200
    a_token = r.data["access_token"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {a_token}")
    ctx = client.get("/api/v1/me/context").data
    assert ctx["institute"]["slug"] == "alpha"
    assert [c["id"] for c in ctx["campuses"]] == [str(world.a1)]  # campus-scoped role in A

    outsider = client_for(world.a_admin)
    r = outsider.post("/api/v1/auth/switch-institute", {"institute_id": str(world.b.id)}, format="json")
    assert r.status_code == 404


def test_refresh_rotation_and_reuse_detection(world):
    r = login("admin@alpha.test")
    first = r.data["refresh_token"]
    rotated = APIClient().post("/api/v1/auth/refresh", {"refresh_token": first}, format="json")
    assert rotated.status_code == 200 and rotated.data["refresh_token"] != first
    replay = APIClient().post("/api/v1/auth/refresh", {"refresh_token": first}, format="json")
    assert replay.status_code == 401
    # The whole family is now revoked: the legitimately rotated token is dead too.
    after = APIClient().post("/api/v1/auth/refresh", {"refresh_token": rotated.data["refresh_token"]}, format="json")
    assert after.status_code == 401
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {rotated.data['access_token']}")
    assert client.get("/api/v1/me/context").status_code == 401


def test_logout_revokes_access_immediately(world):
    client = client_for(world.a_admin, institute_id=world.a.id)
    assert client.get("/api/v1/campuses").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/campuses").status_code == 401


def test_tampered_or_foreign_tokens_rejected(world):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer not-a-jwt")
    assert client.get("/api/v1/me/context").status_code == 401
    import jwt
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    forged = jwt.encode(
        {
            "typ": "access",
            "sub": str(world.a_admin.id),
            "sid": "x",
            "tid": str(world.a.id),
            "iss": "yadunex",
            "aud": "yadunex-api",
            "iat": 1,
            "exp": 9999999999,
        },
        Ed25519PrivateKey.generate(),
        algorithm="EdDSA",
    )
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {forged}")
    assert client.get("/api/v1/me/context").status_code == 401


@pytest.mark.req("FR-IAM-004")
def test_totp_enrolment_and_mfa_login(world, totp_now):
    client = client_for(world.a_admin)
    enroll = client.post("/api/v1/me/mfa/totp:enroll")
    secret = enroll.data["secret"]
    assert client.post("/api/v1/me/mfa/totp:confirm", {"code": "000000"}, format="json").status_code == 422
    assert client.post("/api/v1/me/mfa/totp:confirm", {"code": totp_now(secret)}, format="json").status_code == 200

    r = login("admin@alpha.test")
    assert r.data["mfa_required"] is True and "access_token" not in r.data
    bad = APIClient().post(
        "/api/v1/auth/mfa/verify", {"mfa_token": r.data["mfa_token"], "code": "123456"}, format="json"
    )
    assert bad.status_code == 401
    # The confirm step consumed the current code: replay is refused, so use the next window's code.
    import pyotp
    from django.utils import timezone as tz

    nxt = pyotp.TOTP(secret).at(tz.now(), counter_offset=1)
    ok = APIClient().post("/api/v1/auth/mfa/verify", {"mfa_token": r.data["mfa_token"], "code": nxt}, format="json")
    assert ok.status_code == 200 and ok.data["access_token"]
    replay = APIClient().post("/api/v1/auth/mfa/verify", {"mfa_token": r.data["mfa_token"], "code": nxt}, format="json")
    assert replay.status_code == 401


def test_session_listing_and_revocation(world):
    c1 = client_for(world.a_admin)
    c2 = client_for(world.a_admin)
    sessions = c1.get("/api/v1/me/sessions").data["data"]
    assert len(sessions) == 2
    other = next(s for s in sessions if not s["current"])
    assert c1.post(f"/api/v1/me/sessions/{other['id']}:revoke").status_code == 204
    assert c2.get("/api/v1/me/context").status_code == 401
    # cannot revoke someone else's session
    stranger = client_for(world.b_admin)
    mine = c1.get("/api/v1/me/sessions").data["data"][0]["id"]
    assert stranger.post(f"/api/v1/me/sessions/{mine}:revoke").status_code == 404


class TestInvitations:
    def test_new_user_accepts_with_strong_password(self, world, django_capture_on_commit_callbacks):
        from tests.conftest import invite_token_from_outbox

        admin = client_for(world.a_admin, institute_id=world.a.id)
        with django_capture_on_commit_callbacks(execute=True):
            r = admin.post(
                "/api/v1/iam/members",
                {"email": "new.teacher@alpha.test", "first_name": "Nia", "member_type": "faculty"},
                format="json",
            )
        assert r.status_code == 201, r.data
        token = invite_token_from_outbox("new.teacher@alpha.test")
        weak = APIClient().post("/api/v1/auth/accept-invite", {"token": token, "password": "short"}, format="json")
        assert weak.status_code == 422
        ok = APIClient().post("/api/v1/auth/accept-invite", {"token": token, "password": PASSWORD}, format="json")
        assert ok.status_code == 200 and ok.data["institute_id"] == str(world.a.id)
        again = APIClient().post("/api/v1/auth/accept-invite", {"token": token, "password": PASSWORD}, format="json")
        assert again.status_code == 404  # single use

    def test_existing_identity_must_prove_ownership(self, world, django_capture_on_commit_callbacks):
        from tests.conftest import invite_token_from_outbox

        admin = client_for(world.b_admin, institute_id=world.b.id)
        with django_capture_on_commit_callbacks(execute=True):
            admin.post(
                "/api/v1/iam/members",
                {"email": "admin@alpha.test", "first_name": "A", "member_type": "staff"},
                format="json",
            )
        token = invite_token_from_outbox("admin@alpha.test")
        hijack = APIClient().post(
            "/api/v1/auth/accept-invite", {"token": token, "password": "Attacker-Chosen-99"}, format="json"
        )
        assert hijack.status_code == 401
        ok = APIClient().post("/api/v1/auth/accept-invite", {"token": token, "password": PASSWORD}, format="json")
        assert ok.status_code == 200

    def test_garbage_tokens(self, db):
        for token in ("", "abc", "zz.yy", "00000000000000000000000000000000.x"):
            r = APIClient().post("/api/v1/auth/accept-invite", {"token": token, "password": PASSWORD}, format="json")
            assert r.status_code in (404, 422)
