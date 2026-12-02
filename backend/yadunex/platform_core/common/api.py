"""Base API classes. Every tenant endpoint inherits TenantAPIMixin, which enforces — on the server —
tenant context, module enablement/entitlement, read-only mode, RBAC and campus scoping."""

from django.conf import settings
from rest_framework import viewsets
from rest_framework.permissions import SAFE_METHODS
from rest_framework.views import APIView

from .context import deactivate, get_current
from .errors import MfaRequired, PermissionDeniedError, TenantContextRequired, TenantReadOnly


class ContextCleanupMixin:
    """Guarantee the tenant context never outlives the request (defence in depth)."""

    def dispatch(self, request, *args, **kwargs):
        try:
            return super().dispatch(request, *args, **kwargs)
        finally:
            deactivate()


class TenantAPIMixin(ContextCleanupMixin):
    module_code: str = ""
    permission_map: dict[str, str] = {}
    campus_field: str | None = None  # None → institute-level resource
    allow_when_read_only = False

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        ctx = get_current()
        if ctx is None:
            raise TenantContextRequired()
        from yadunex.platform_core.modules import services as modules
        from yadunex.platform_core.rbac.authorizer import Authorizer

        self.ctx = ctx
        modules.ensure_enabled(self.module_code)
        if request.method not in SAFE_METHODS and ctx.read_only and not self.allow_when_read_only:
            raise TenantReadOnly()
        self.authz = Authorizer.for_context(ctx)

    # --- permission helpers ---------------------------------------------------------------------
    def perm(self, key: str | None = None) -> str:
        key = key or getattr(self, "action", None) or self.request.method.lower()
        return self.permission_map[key]

    def require(self, code: str, campus_id=None) -> None:
        if not self.authz.allows(code, campus_id):
            raise PermissionDeniedError()

    def scope_queryset(self, qs, code: str):
        from yadunex.platform_core.rbac.authorizer import ALL

        if self.campus_field is None:
            if not self.authz.allows(code, None):
                raise PermissionDeniedError()
            return qs
        allowed = self.authz.allowed_campuses(code)
        if allowed != ALL and not allowed:
            raise PermissionDeniedError()
        if allowed != ALL:
            qs = qs.filter(**{f"{self.campus_field}__in": list(allowed)})
        active_campus = self.request.headers.get("X-Campus-Id")
        if active_campus:  # narrows, never widens
            try:
                qs = qs.filter(**{self.campus_field: active_campus})
            except Exception:  # noqa: BLE001 - malformed id → empty result
                qs = qs.none()
        return qs


class TenantViewSet(TenantAPIMixin, viewsets.GenericViewSet):
    pass


class TenantAPIView(TenantAPIMixin, APIView):
    pass


PLATFORM_PERMISSIONS = {
    "platform.tenant.view": {"super_admin", "support", "billing", "auditor"},
    "platform.tenant.manage": {"super_admin"},
    "platform.catalog.view": {"super_admin", "support", "billing", "auditor"},
    "platform.audit.view": {"super_admin", "auditor"},
}


class PlatformAPIView(ContextCleanupMixin, APIView):
    """Platform realm (Super Admin console). Requires platform staff membership + MFA; never a tenant."""

    platform_permission_map: dict[str, str] = {}

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        from yadunex.platform_core.identity.models import PlatformStaff

        staff = PlatformStaff.objects.filter(user=request.user, status="active").first()
        if staff is None:
            raise PermissionDeniedError()
        if settings.YX_AUTH["PLATFORM_REQUIRE_MFA"] and not request.auth_session.mfa_satisfied:
            raise MfaRequired("The platform console requires multi-factor authentication")
        code = self.platform_permission_map[request.method.lower()]
        if staff.role not in PLATFORM_PERMISSIONS[code]:
            raise PermissionDeniedError()
        self.staff = staff
