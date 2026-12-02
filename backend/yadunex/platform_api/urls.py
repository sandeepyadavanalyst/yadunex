from django.urls import path, re_path

from . import billing_views as b
from . import views

urlpatterns = [
    path("dashboard", views.DashboardView.as_view()),
    path("institutes", views.InstituteListView.as_view()),
    path("institutes/<uuid:pk>", views.InstituteDetailView.as_view()),
    re_path(
        r"^institutes/(?P<pk>[0-9a-f-]{36}):(?P<transition>activate|suspend|deactivate)$",
        views.InstituteStatusView.as_view(),
    ),
    path("catalog/modules", views.ModuleCatalogView.as_view()),
    path("audit", views.PlatformAuditView.as_view()),
    path("billing/features", b.FeatureCatalogView.as_view()),
    path("billing/plans", b.PlanListView.as_view()),
    path("billing/plans/<slug:code>/drafts", b.PlanDraftView.as_view()),
    path("billing/plan-versions/<uuid:pk>", b.PlanVersionView.as_view()),
    path("billing/plan-versions/<uuid:pk>:publish", b.PlanVersionPublishView.as_view()),
    path("billing/revenue", b.RevenueView.as_view()),
    path("billing/invoices", b.InvoiceListView.as_view()),
    path("billing/invoices/<uuid:pk>", b.InvoiceDetailView.as_view()),
    re_path(
        r"^billing/invoices/(?P<pk>[0-9a-f-]{36}):(?P<command>record-payment|void)$", b.InvoiceCommandView.as_view()
    ),
    path("billing/plan-change-requests", b.PlanChangeRequestListView.as_view()),
    re_path(
        r"^billing/plan-change-requests/(?P<pk>[0-9a-f-]{36}):(?P<outcome>done|declined)$",
        b.PlanChangeRequestResolveView.as_view(),
    ),
    path("institutes/<uuid:pk>/subscription", b.SubscriptionView.as_view()),
    re_path(
        r"^institutes/(?P<pk>[0-9a-f-]{36})/subscription:(?P<command>change-plan|cancel|reactivate|set-addon)$",
        b.SubscriptionCommandView.as_view(),
    ),
    path("institutes/<uuid:pk>/overrides", b.OverrideListView.as_view()),
    path("institutes/<uuid:pk>/overrides/<uuid:override_id>:revoke", b.OverrideRevokeView.as_view()),
]
