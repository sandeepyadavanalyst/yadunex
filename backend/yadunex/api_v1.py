"""/api/v1 — the single tenant API contract shared by web and mobile clients."""

from django.db import transaction
from django.urls import path, re_path
from rest_framework.routers import SimpleRouter

from yadunex.platform_core.audit.api import AuditLogViewSet
from yadunex.platform_core.billing import api as billing_api
from yadunex.platform_core.configuration import api as config_api
from yadunex.platform_core.identity import api as identity_api
from yadunex.platform_core.modules import api as modules_api
from yadunex.platform_core.rbac import api as rbac_api
from yadunex.platform_core.tenancy import api as tenancy_api

router = SimpleRouter(trailing_slash=False)
router.register("campuses", tenancy_api.CampusViewSet, basename="campus")
router.register("iam/members", tenancy_api.MemberViewSet, basename="member")
router.register("iam/roles", rbac_api.RoleViewSet, basename="role")
router.register("iam/assignments", rbac_api.AssignmentViewSet, basename="assignment")
router.register("iam/overrides", rbac_api.OverrideViewSet, basename="override")
router.register("audit/logs", AuditLogViewSet, basename="audit-log")

# Auth endpoints manage their own transactions so failure bookkeeping (lockout counters, token-reuse
# revocation) is committed even when the request returns an error.
non_atomic = transaction.non_atomic_requests

urlpatterns = [
    path("auth/login", non_atomic(identity_api.LoginView.as_view())),
    path("auth/mfa/verify", non_atomic(identity_api.MfaVerifyView.as_view())),
    path("auth/refresh", non_atomic(identity_api.RefreshView.as_view())),
    path("auth/logout", identity_api.LogoutView.as_view()),
    path("auth/switch-institute", identity_api.SwitchInstituteView.as_view()),
    path("auth/accept-invite", identity_api.AcceptInviteView.as_view()),
    path("me/context", identity_api.MeContextView.as_view()),
    path("me/sessions", identity_api.SessionsView.as_view()),
    path("me/sessions/<uuid:pk>:revoke", identity_api.RevokeSessionView.as_view()),
    path("me/mfa/totp:enroll", identity_api.TotpEnrollView.as_view()),
    path("me/mfa/totp:confirm", identity_api.TotpConfirmView.as_view()),
    path("institute", tenancy_api.InstituteProfileView.as_view()),
    path("campuses/<uuid:pk>:archive", tenancy_api.CampusArchiveView.as_view()),
    re_path(
        r"^iam/members/(?P<pk>[0-9a-f-]{36}):(?P<status>suspend|reactivate|end)$",
        tenancy_api.MemberStatusView.as_view(),
    ),
    path("iam/assignments/<uuid:pk>:end", rbac_api.EndAssignmentView.as_view()),
    path("config/settings", config_api.SettingsListView.as_view()),
    path("config/settings/<str:key>", config_api.SettingDetailView.as_view()),
    path("config/settings/<str:key>/history", config_api.SettingHistoryView.as_view()),
    path("modules", modules_api.ModuleListView.as_view()),
    path("modules/<slug:code>:enable", modules_api.ModuleEnableView.as_view()),
    path("modules/<slug:code>:disable", modules_api.ModuleDisableView.as_view()),
    path("billing/subscription", billing_api.SubscriptionView.as_view()),
    path("billing/plans", billing_api.AvailablePlansView.as_view()),
    path("billing/invoices", billing_api.InvoiceListView.as_view()),
    path("billing/invoices/<uuid:pk>", billing_api.InvoiceDetailView.as_view()),
    path("billing/plan-change-requests", billing_api.PlanChangeRequestView.as_view()),
    *router.urls,
]
