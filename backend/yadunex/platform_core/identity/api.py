from django.conf import settings
from rest_framework import serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from yadunex.platform_core.common.api import ContextCleanupMixin
from yadunex.platform_core.common.context import get_current
from yadunex.platform_core.common.errors import NotFoundError

from . import services
from .models import AuthSession


class _Public(ContextCleanupMixin, APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=254)
    password = serializers.CharField(max_length=256, trim_whitespace=False)
    institute_id = serializers.UUIDField(required=False, allow_null=True)
    client_type = serializers.ChoiceField(choices=["web", "ios", "android"], default="web")
    device_name = serializers.CharField(max_length=128, required=False, default="")


class LoginView(_Public):
    manages_own_transactions = True  # see api_v1.py: wrapped in non_atomic_requests

    def post(self, request):
        s = LoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        institute_id = d.get("institute_id") or _host_institute_id(request)
        result = services.login(
            d["identifier"],
            d["password"],
            client_type=d["client_type"],
            device_name=d["device_name"],
            institute_id=institute_id,
        )
        return Response(_with_memberships(result))


class MfaVerifySerializer(serializers.Serializer):
    mfa_token = serializers.CharField()
    code = serializers.RegexField(r"^\d{6}$")
    institute_id = serializers.UUIDField(required=False, allow_null=True)
    client_type = serializers.ChoiceField(choices=["web", "ios", "android"], default="web")
    device_name = serializers.CharField(max_length=128, required=False, default="")


class MfaVerifyView(_Public):
    manages_own_transactions = True  # see api_v1.py: wrapped in non_atomic_requests

    def post(self, request):
        s = MfaVerifySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        result = services.complete_mfa(
            d["mfa_token"],
            d["code"],
            client_type=d["client_type"],
            device_name=d["device_name"],
            institute_id=d.get("institute_id") or _host_institute_id(request),
        )
        return Response(_with_memberships(result))


class RefreshView(_Public):
    manages_own_transactions = True  # see api_v1.py: wrapped in non_atomic_requests

    def post(self, request):
        token = request.data.get("refresh_token")
        if not isinstance(token, str) or not token:
            raise serializers.ValidationError({"refresh_token": ["This field is required."]})
        return Response(services.refresh(token))


class AcceptInviteSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=200)
    password = serializers.CharField(max_length=256, trim_whitespace=False)


class AcceptInviteView(_Public):
    def post(self, request):
        from yadunex.platform_core.tenancy.services import accept_invitation

        s = AcceptInviteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user, membership = accept_invitation(token=s.validated_data["token"], password=s.validated_data["password"])
        return Response({"status": "accepted", "institute_id": str(membership.tenant_id)})


def _host_institute_id(request):
    from yadunex.platform_core.tenancy.services import resolve_host

    inst = resolve_host(request.get_host())
    return inst.id if inst else None


def _with_memberships(result: dict) -> dict:
    if result.get("mfa_required"):
        return result
    from yadunex.platform_core.tenancy.services import memberships_for_user

    session = AuthSession.objects.select_related("user").get(id=result["session_id"])
    return {**result, "memberships": memberships_for_user(session.user)}


class _Authed(ContextCleanupMixin, APIView):
    permission_classes = [IsAuthenticated]


class LogoutView(_Authed):
    def post(self, request):
        services.revoke_session(request.auth_session)
        return Response(status=204)


class SwitchInstituteView(_Authed):
    def post(self, request):
        institute_id = request.data.get("institute_id")
        try:
            import uuid

            institute_id = uuid.UUID(str(institute_id))
        except ValueError:
            raise NotFoundError("Institute not found") from None
        return Response(services.switch_institute(request.auth_session, institute_id))


class SessionsView(_Authed):
    def get(self, request):
        rows = AuthSession.objects.filter(user=request.user, revoked_at__isnull=True).order_by("-last_used_at")
        return Response(
            {
                "data": [
                    {
                        "id": str(s.id),
                        "client_type": s.client_type,
                        "device_name": s.device_name,
                        "ip": s.ip,
                        "user_agent": s.user_agent,
                        "last_used_at": s.last_used_at,
                        "current": s.id == request.auth_session.id,
                        "institute_id": str(s.tenant_id) if s.tenant_id else None,
                    }
                    for s in rows
                ]
            }
        )


class RevokeSessionView(_Authed):
    def post(self, request, pk):
        session = AuthSession.objects.filter(id=pk, user=request.user).first()
        if session is None:
            raise NotFoundError()
        services.revoke_session(session, "user_revoked")
        return Response(status=204)


class TotpEnrollView(_Authed):
    def post(self, request):
        return Response(services.enroll_totp(request.user))


class TotpConfirmView(_Authed):
    def post(self, request):
        code = str(request.data.get("code", ""))
        services.confirm_totp(request.user, request.auth_session, code)
        return Response({"status": "enabled"})


class MeContextView(_Authed):
    """Drives dynamic UI (docs/09 §6). UI hints only — the server enforces everything independently."""

    def get(self, request):
        from yadunex.platform_core.tenancy.services import memberships_for_user

        user = request.user
        body = {
            "user": {
                "id": str(user.id),
                "email": user.email,
                "locale": user.preferred_locale,
                "mfa_enabled": services.confirmed_totp(user) is not None,
                "preferences": user.preferences or {},
            },
            "memberships": memberships_for_user(user),
            "institute": None,
            "client": {
                "type": request.auth_session.client_type,
                "min_app_version": settings.YX_AUTH["MIN_APP_VERSION"] or None,
            },
        }
        ctx = get_current()
        if ctx is not None:
            body.update(_tenant_context_payload(ctx))
        return Response(body)


def _tenant_context_payload(ctx) -> dict:
    from yadunex.platform_core.common.modules import registry
    from yadunex.platform_core.modules import services as modules
    from yadunex.platform_core.rbac.authorizer import Authorizer
    from yadunex.platform_core.rbac.models import RoleAssignment
    from yadunex.platform_core.tenancy.models import Campus, Institute, PersonProfile

    inst = Institute.objects.get(id=ctx.tenant_id)
    authz = Authorizer.for_context(ctx)
    permissions = authz.effective_codes([p.code for p in registry.permissions()])
    enabled = modules.enabled_codes()
    campus_names = dict(Campus.objects.values_list("id", "name"))
    assignments = RoleAssignment.objects.filter(membership_id=ctx.membership_id, valid_to__isnull=True).select_related(
        "role"
    )
    visible_campuses = {str(a.scope_id) for a in assignments if a.scope_type == "campus"}
    if any(a.scope_type == "institute" for a in assignments):
        visible_campuses = {str(c) for c in campus_names}
    profile = PersonProfile.objects.filter(membership_id=ctx.membership_id).first()
    nav = [
        {"key": n.key, "label": n.label, "path": n.path, "icon": n.icon, "group": n.group}
        for m in registry.all()
        if m.code in enabled
        for n in m.nav
        if n.permission in permissions
    ]
    return {
        "institute": {
            "id": str(inst.id),
            "slug": inst.slug,
            "name": inst.display_name,
            "branding": inst.branding,
            "status": inst.status,
            "read_only": inst.read_only,
            "timezone": inst.default_timezone,
            "currency": inst.default_currency,
            "locale": inst.default_locale,
        },
        "profile": {"display_name": profile.display_name} if profile else None,
        "campuses": sorted(
            [
                {"id": c, "name": campus_names[uuid_key]}
                for uuid_key in campus_names
                if (c := str(uuid_key)) in visible_campuses
            ],
            key=lambda c: c["name"],
        ),
        "roles": [
            {
                "assignment_id": str(a.id),
                "role": a.role.name,
                "role_code": a.role.code,
                "scope": {
                    "type": a.scope_type,
                    "id": str(a.scope_id) if a.scope_id else None,
                    "name": campus_names.get(a.scope_id) if a.scope_type == "campus" else inst.display_name,
                },
            }
            for a in assignments
        ],
        "modules": {m["code"]: {"enabled": m["enabled"], "entitled": m["entitled"]} for m in modules.tenant_catalog()},
        "permissions": permissions,
        "navigation": nav,
        "billing": _billing_summary(inst.id) if "billing.subscription.view" in permissions else None,
        "rbac_version": inst.rbac_version,
        "config_version": inst.config_version,
    }


def _billing_summary(tenant_id) -> dict | None:
    from yadunex.platform_core.billing.entitlements import live_subscription

    sub = live_subscription(tenant_id)
    if sub is None:
        return None
    return {
        "status": sub.status,
        "plan": sub.plan_version.plan.name,
        "trial_ends_at": sub.trial_ends_at,
        "current_period_end": sub.current_period_end,
        "grace_ends_at": sub.grace_ends_at,
        "cancel_at_period_end": sub.cancel_at_period_end,
    }


# --- password reset / change, profile -------------------------------------------------------------------
class ForgotPasswordView(_Public):
    def post(self, request):
        identifier = request.data.get("identifier") or request.data.get("email")
        if not isinstance(identifier, str) or not identifier.strip() or len(identifier) > 254:
            raise serializers.ValidationError({"identifier": ["This field is required."]})
        services.request_password_reset(identifier)
        # Same answer whether or not the account exists.
        return Response({"status": "accepted"}, status=202)


class ResetPasswordSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=200)
    password = serializers.CharField(max_length=256, trim_whitespace=False)


class ResetPasswordView(_Public):
    def post(self, request):
        s = ResetPasswordSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.reset_password(s.validated_data["token"], s.validated_data["password"])
        return Response({"status": "password_reset"})


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(max_length=256, trim_whitespace=False)
    new_password = serializers.CharField(max_length=256, trim_whitespace=False)


class ChangePasswordView(_Authed):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        s = ChangePasswordSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.change_password(
            request.user, request.auth_session, s.validated_data["current_password"], s.validated_data["new_password"]
        )
        return Response({"status": "password_changed"})


class ProfileUpdateSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=100, required=False)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    locale = serializers.CharField(max_length=16, required=False, allow_blank=True)
    preferences = serializers.DictField(required=False)


class ProfileView(_Authed):
    """The signed-in person: identity-level settings everywhere, plus their profile in the current institute."""

    def _payload(self, request):
        user = request.user
        out = {
            "email": user.email,
            "phone_e164": user.phone_e164,
            "locale": user.preferred_locale,
            "preferences": user.preferences or {},
            "mfa_enabled": services.confirmed_totp(user) is not None,
            "password_changed_at": user.password_changed_at,
            "profile": None,
        }
        p = self._person(request)
        if p is not None:
            out["profile"] = {
                "first_name": p.first_name,
                "last_name": p.last_name,
                "display_name": p.display_name,
                "phone": p.phone,
            }
        return out

    def _person(self, request):
        ctx = get_current()
        if ctx is None or ctx.membership_id is None:
            return None
        from yadunex.platform_core.tenancy.models import PersonProfile

        return PersonProfile.objects.filter(membership_id=ctx.membership_id).first()

    def get(self, request):
        return Response(self._payload(request))

    def patch(self, request):
        from django.db import transaction

        from yadunex.platform_core.audit import services as audit

        s = ProfileUpdateSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        with transaction.atomic():
            if "locale" in d or "preferences" in d:
                services.update_preferences(request.user, locale=d.get("locale"), preferences=d.get("preferences"))
            fields = [f for f in ("first_name", "last_name", "phone") if f in d]
            if fields:
                p = self._person(request)
                if p is None:
                    raise NotFoundError("Select an institute to edit your profile")
                ctx = get_current()
                if ctx.read_only:
                    from yadunex.platform_core.common.errors import TenantReadOnly

                    raise TenantReadOnly()
                if "first_name" in d and not d["first_name"].strip():
                    raise serializers.ValidationError({"first_name": ["This field may not be blank."]})
                before = {f: getattr(p, f) for f in fields}
                for f in fields:
                    setattr(p, f, d[f].strip())
                p.save()
                audit.record(
                    "profile.update_self",
                    "tenancy.person_profile",
                    p.id,
                    changes=audit.diff(before, {f: getattr(p, f) for f in fields}),
                )
        return Response(self._payload(request))
