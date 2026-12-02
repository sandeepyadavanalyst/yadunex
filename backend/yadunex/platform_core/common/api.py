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

    def get_throttles(self):
        return [*super().get_throttles(), TenantRateThrottle()]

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

    #: scope type -> ORM lookup on this view's model (see Authorizer.query_filter). Views that only know
    #: their campus can keep setting `campus_field`.
    scope_fields: dict[str, str] | None = None

    #: Shared reference data (programs, subjects, years…): readable by anyone holding the view permission at
    #: ANY scope; writes are still checked against the record's exact scope.
    catalog: bool = False

    def get_scope_fields(self) -> dict[str, str] | None:
        if self.scope_fields is not None:
            return self.scope_fields
        return {"campus": self.campus_field} if self.campus_field else None

    def scope_queryset(self, qs, code: str):
        from yadunex.platform_core.rbac.authorizer import ALL, NONE

        if self.catalog:
            if not self.authz.allows_anywhere(code):
                raise PermissionDeniedError()
            return qs
        fields = self.get_scope_fields()
        if fields is None:  # institute-level resource
            if not self.authz.allows(code, None):
                raise PermissionDeniedError()
            return qs
        visible = self.authz.query_filter(code, fields)
        if visible == NONE:
            if not self.authz.has_any_allow(code):
                raise PermissionDeniedError()
            return qs.none()
        if visible != ALL:
            qs = qs.filter(visible).distinct()
        active_campus = self.request.headers.get("X-Campus-Id")
        if active_campus and "campus" in fields:  # narrows, never widens
            try:
                qs = qs.filter(**{fields["campus"]: active_campus})
            except Exception:  # noqa: BLE001 - malformed id → empty result
                qs = qs.none()
        return qs

    def require_target(self, code: str, target) -> None:
        if not self.authz.allows(code, target=target):
            raise PermissionDeniedError()


class TenantViewSet(TenantAPIMixin, viewsets.GenericViewSet):
    pass


class TenantAPIView(TenantAPIMixin, APIView):
    pass


PLATFORM_PERMISSIONS = {
    "platform.tenant.view": {"super_admin", "support", "billing", "auditor"},
    "platform.tenant.manage": {"super_admin"},
    "platform.catalog.view": {"super_admin", "support", "billing", "auditor"},
    "platform.audit.view": {"super_admin", "auditor"},
    "platform.billing.view": {"super_admin", "billing", "support", "auditor"},
    "platform.billing.manage": {"super_admin", "billing"},
    "platform.plan.manage": {"super_admin"},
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


class TenantRateThrottle:
    """Per-tenant API rate limit from the subscription (`rate:api_requests_per_min`), shared by all users
    of the institute — protects other tenants from a noisy neighbour (NFR-PERF-006)."""

    def allow_request(self, request, view) -> bool:
        import time

        from django.core.cache import cache

        from yadunex.platform_core.billing import entitlements

        ctx = get_current()
        if ctx is None:
            return True
        limit = entitlements.value("rate:api_requests_per_min", ctx.tenant_id)
        if limit is None:
            return True
        window = int(time.time() // 60)
        key = f"t:{ctx.tenant_id}:rl:{window}"
        cache.add(key, 0, 70)
        try:
            count = cache.incr(key)
        except ValueError:
            cache.set(key, 1, 70)
            count = 1
        self._wait = 60 - (time.time() % 60)
        return count <= limit

    def wait(self):
        return getattr(self, "_wait", 60)
