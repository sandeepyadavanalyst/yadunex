from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

urlpatterns = [
    path("api/v1/", include("yadunex.api_v1")),
    path("platform/v1/", include("yadunex.platform_api.urls")),
    path("api/schema", SpectacularAPIView.as_view(), name="openapi-schema"),
]
