"""Platform realm API (/platform/v1): the Super Admin console backend. Separate from tenant APIs."""

from django.db.models import Count
from rest_framework import serializers
from rest_framework.response import Response

from yadunex.platform_core.audit.models import PlatformAuditLog
from yadunex.platform_core.common.api import PlatformAPIView
from yadunex.platform_core.common.errors import NotFoundError
from yadunex.platform_core.common.modules import registry
from yadunex.platform_core.tenancy import services as tenancy
from yadunex.platform_core.tenancy.models import Institute


class CampusInput(serializers.Serializer):
    code = serializers.RegexField(r"^[A-Z0-9][A-Z0-9_-]{0,31}$")
    name = serializers.CharField(max_length=255)
    address = serializers.JSONField(required=False, default=dict)


class AdminInput(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")


class OnboardSerializer(serializers.Serializer):
    slug = serializers.RegexField(r"^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$")
    legal_name = serializers.CharField(max_length=255)
    display_name = serializers.CharField(max_length=255)
    institute_type = serializers.ChoiceField(choices=Institute.Type.choices)
    default_locale = serializers.CharField(max_length=16, default="en")
    default_timezone = serializers.CharField(max_length=64, default="UTC")
    default_currency = serializers.RegexField(r"^[A-Z]{3}$", default="USD")
    onboarding_template = serializers.ChoiceField(choices=["k12", "college", "coaching", "training", ""], default="")
    plan_code = serializers.SlugField(default="trial")
    billing_period = serializers.ChoiceField(choices=["monthly", "quarterly", "annual"], default="monthly")
    billing_currency = serializers.RegexField(r"^[A-Z]{3}$", default="USD")
    campuses = CampusInput(many=True, allow_empty=False)
    admin = AdminInput()

    def validate_default_timezone(self, value):
        import zoneinfo

        if value not in zoneinfo.available_timezones():
            raise serializers.ValidationError("Unknown time zone")
        return value


def institute_payload(inst: Institute) -> dict:
    return {
        "id": str(inst.id),
        "slug": inst.slug,
        "legal_name": inst.legal_name,
        "display_name": inst.display_name,
        "institute_type": inst.institute_type,
        "status": inst.status,
        "status_reason": inst.status_reason,
        "status_hold": inst.status_hold,
        "default_timezone": inst.default_timezone,
        "default_currency": inst.default_currency,
        "created_at": inst.created_at,
    }


class InstituteListView(PlatformAPIView):
    platform_permission_map = {"get": "platform.tenant.view", "post": "platform.tenant.manage"}

    def get(self, request):
        qs = Institute.objects.order_by("display_name")
        if status := request.query_params.get("status"):
            qs = qs.filter(status=status)
        if q := request.query_params.get("q"):
            qs = qs.filter(display_name__icontains=q)
        return Response({"data": [institute_payload(i) for i in qs[:500]]})

    def post(self, request):
        s = OnboardSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        institute, _ = tenancy.onboard_institute(data=s.validated_data, actor_user_id=request.user.id)
        return Response(institute_payload(institute), status=201)


class InstituteDetailView(PlatformAPIView):
    platform_permission_map = {"get": "platform.tenant.view"}

    def get(self, request, pk):
        inst = Institute.objects.filter(id=pk).first()
        if inst is None:
            raise NotFoundError()
        return Response(institute_payload(inst))


class InstituteStatusView(PlatformAPIView):
    platform_permission_map = {"post": "platform.tenant.manage"}
    TARGETS = {
        "activate": Institute.Status.ACTIVE,
        "suspend": Institute.Status.SUSPENDED,
        "deactivate": Institute.Status.DEACTIVATED,
    }

    def post(self, request, pk, transition):
        inst = Institute.objects.select_for_update().filter(id=pk).first()
        if inst is None:
            raise NotFoundError()
        tenancy.change_institute_status(
            inst, self.TARGETS[transition], reason=str(request.data.get("reason", "")), actor_user_id=request.user.id
        )
        return Response(institute_payload(inst))


class DashboardView(PlatformAPIView):
    """Platform KPIs from non-PII aggregates only (docs/03 §5.2)."""

    platform_permission_map = {"get": "platform.tenant.view"}

    def get(self, request):
        by_status = dict(Institute.objects.values_list("status").annotate(n=Count("id")).values_list("status", "n"))
        return Response(
            {
                "institutes": {"total": sum(by_status.values()), "by_status": by_status},
                "modules": {
                    "catalog": len(registry.all()),
                    "implemented": sum(1 for m in registry.all() if m.implemented),
                },
            }
        )


class ModuleCatalogView(PlatformAPIView):
    platform_permission_map = {"get": "platform.catalog.view"}

    def get(self, request):
        return Response(
            {
                "data": [
                    {
                        "code": m.code,
                        "name": m.name,
                        "tier": m.tier,
                        "toggleable": m.toggleable,
                        "implemented": m.implemented,
                        "depends_on": m.hard_dependencies(),
                        "permissions": [p.code for p in m.permissions],
                    }
                    for m in registry.all()
                ]
            }
        )


class PlatformAuditView(PlatformAPIView):
    platform_permission_map = {"get": "platform.audit.view"}

    def get(self, request):
        rows = PlatformAuditLog.objects.order_by("-occurred_at")[:200]
        return Response(
            {
                "data": [
                    {
                        "id": str(r.id),
                        "occurred_at": r.occurred_at,
                        "actor_user_id": r.actor_user_id,
                        "target_tenant_id": r.target_tenant_id,
                        "action": r.action,
                        "entity_type": r.entity_type,
                        "entity_id": r.entity_id,
                        "changes": r.changes,
                        "context": r.context,
                    }
                    for r in rows
                ]
            }
        )
