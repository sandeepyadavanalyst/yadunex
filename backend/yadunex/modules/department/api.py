from rest_framework import mixins, serializers
from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView, TenantViewSet
from yadunex.platform_core.rbac.scopes import ScopeTarget

from . import services
from .models import OrgUnit


class OrgUnitSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrgUnit
        fields = ["id", "code", "name", "unit_type", "parent_id", "campus_id", "head_membership_id", "status", "path"]


class OrgUnitWrite(serializers.Serializer):
    code = serializers.RegexField(r"^[A-Za-z0-9_-]{1,32}$", required=False)
    name = serializers.CharField(max_length=255, required=False)
    unit_type = serializers.ChoiceField(OrgUnit.UnitType.choices, required=False)
    parent_id = serializers.UUIDField(required=False, allow_null=True)
    campus_id = serializers.UUIDField(required=False, allow_null=True)
    head_membership_id = serializers.UUIDField(required=False, allow_null=True)


class OrgUnitViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "department"
    catalog = True
    serializer_class = OrgUnitSerializer
    permission_map = {
        "list": "department.unit.view",
        "retrieve": "department.unit.view",
        "create": "department.unit.configure",
        "partial_update": "department.unit.configure",
    }

    def get_queryset(self):
        qs = OrgUnit.objects.order_by("path")
        if self.request.query_params.get("include_archived") != "1":
            qs = qs.filter(status="active")
        return self.scope_queryset(qs, "department.unit.view")

    def create(self, request):
        s = OrgUnitWrite(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        missing = {f: ["This field is required."] for f in ("code", "name") if f not in d}
        if missing:
            raise serializers.ValidationError(missing)
        parent = services.get_unit(d["parent_id"]) if d.get("parent_id") else None
        target = services.target_of(parent) if parent else ScopeTarget.of_campus(d.get("campus_id"))
        self.require_target("department.unit.configure", target)
        unit = services.create_unit(
            code=d["code"],
            name=d["name"],
            unit_type=d.get("unit_type", "department"),
            parent_id=d.get("parent_id"),
            campus_id=d.get("campus_id"),
            head_membership_id=d.get("head_membership_id"),
        )
        return Response(OrgUnitSerializer(unit).data, status=201)

    def partial_update(self, request, pk=None):
        unit = self.get_object()
        self.require_target("department.unit.configure", services.target_of(unit))
        s = OrgUnitWrite(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        kwargs = {k: d[k] for k in ("name", "unit_type", "head_membership_id") if k in d}
        if "parent_id" in d:
            if d["parent_id"]:
                self.require_target("department.unit.configure", services.target_of(services.get_unit(d["parent_id"])))
            kwargs["parent_id"] = d["parent_id"]
        unit = services.update_unit(unit, **kwargs)
        return Response(OrgUnitSerializer(unit).data)


class OrgUnitArchiveView(TenantAPIView):
    module_code = "department"
    permission_map = {"post": "department.unit.configure"}

    def post(self, request, pk):
        unit = services.get_unit(pk)
        self.require_target("department.unit.configure", services.target_of(unit))
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            raise serializers.ValidationError({"reason": ["A reason is required."]})
        return Response(OrgUnitSerializer(services.archive_unit(unit, reason=reason)).data)
