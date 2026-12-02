from django.urls import path, re_path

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
]
