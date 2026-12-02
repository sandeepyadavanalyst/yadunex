from rest_framework import mixins, serializers
from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView, TenantViewSet
from yadunex.platform_core.common.errors import NotFoundError
from yadunex.platform_core.tenancy.models import Membership

from . import services
from .models import Role, RoleAssignment, UserPermissionOverride


class GrantSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=160)
    effect = serializers.ChoiceField(choices=["allow", "deny"], default="allow")


class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = [
            "id",
            "code",
            "name",
            "description",
            "default_scope_type",
            "is_locked",
            "status",
            "version",
            "permissions",
        ]

    def get_permissions(self, obj):
        return [{"code": g.permission_code, "effect": g.effect} for g in obj.grants.all()]


class RoleWriteSerializer(serializers.Serializer):
    code = serializers.SlugField(max_length=64, required=False)
    name = serializers.CharField(max_length=128, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    permissions = GrantSerializer(many=True, required=False)


class RoleViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "iam"
    serializer_class = RoleSerializer
    permission_map = {
        "list": "iam.role.view",
        "retrieve": "iam.role.view",
        "create": "iam.role.configure",
        "partial_update": "iam.role.configure",
    }

    def get_queryset(self):
        return self.scope_queryset(Role.objects.prefetch_related("grants").order_by("name"), "iam.role.view")

    def create(self, request):
        self.require("iam.role.configure")
        s = RoleWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        missing = {f: ["This field is required."] for f in ("code", "name", "permissions") if f not in d}
        if missing:
            raise serializers.ValidationError(missing)
        role = services.create_role(
            code=d["code"], name=d["name"], description=d.get("description", ""), permissions=d["permissions"]
        )
        return Response(RoleSerializer(Role.objects.prefetch_related("grants").get(id=role.id)).data, status=201)

    def partial_update(self, request, pk=None):
        role = self.get_object()
        self.require("iam.role.configure")
        s = RoleWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        services.update_role(
            role, name=d.get("name"), description=d.get("description"), permissions=d.get("permissions")
        )
        return Response(RoleSerializer(Role.objects.prefetch_related("grants").get(id=role.id)).data)


class AssignmentSerializer(serializers.ModelSerializer):
    role_code = serializers.CharField(source="role.code", read_only=True)

    class Meta:
        model = RoleAssignment
        fields = [
            "id",
            "membership_id",
            "role_id",
            "role_code",
            "scope_type",
            "scope_id",
            "source",
            "valid_from",
            "valid_to",
        ]


class AssignmentWriteSerializer(serializers.Serializer):
    membership_id = serializers.UUIDField()
    role_id = serializers.UUIDField()
    scope_type = serializers.ChoiceField(
        choices=["institute", "campus", "org_unit", "program", "section", "subject_offering"]
    )
    scope_id = serializers.UUIDField(required=False, allow_null=True)


class AssignmentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "iam"
    serializer_class = AssignmentSerializer
    permission_map = {"list": "iam.member.view", "retrieve": "iam.member.view", "create": "iam.assignment.assign"}

    def get_queryset(self):
        return self.scope_queryset(
            RoleAssignment.objects.select_related("role").order_by("-valid_from"), "iam.member.view"
        )

    def create(self, request):
        s = AssignmentWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        membership = Membership.objects.filter(id=d["membership_id"]).first()
        if membership is None:
            raise serializers.ValidationError({"membership_id": ["Member not found."]})
        role = Role.objects.filter(id=d["role_id"], status="active").first()
        if role is None:
            raise serializers.ValidationError({"role_id": ["Role not found."]})
        a = services.assign_role(
            membership=membership, role=role, scope_type=d["scope_type"], scope_id=d.get("scope_id"), actor=self.authz
        )
        return Response(AssignmentSerializer(a).data, status=201)


class EndAssignmentView(TenantAPIView):
    module_code = "iam"
    permission_map = {"post": "iam.assignment.assign"}

    def post(self, request, pk):
        a = RoleAssignment.objects.select_related("role").filter(id=pk).first()
        if a is None:
            raise NotFoundError()
        return Response(AssignmentSerializer(services.end_assignment(a, actor=self.authz)).data)


class OverrideSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserPermissionOverride
        fields = [
            "id",
            "membership_id",
            "permission_code",
            "effect",
            "scope_type",
            "scope_id",
            "reason",
            "expires_at",
            "revoked_at",
            "created_at",
        ]


class OverrideWriteSerializer(serializers.Serializer):
    membership_id = serializers.UUIDField()
    permission_code = serializers.CharField(max_length=160)
    effect = serializers.ChoiceField(choices=["allow", "deny"])
    scope_type = serializers.ChoiceField(
        choices=["institute", "campus", "org_unit", "program", "section", "subject_offering"], default="institute"
    )
    scope_id = serializers.UUIDField(required=False, allow_null=True)
    reason = serializers.CharField()
    expires_at = serializers.DateTimeField(required=False, allow_null=True)


class OverrideViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "iam"
    serializer_class = OverrideSerializer
    permission_map = {"list": "iam.member.view", "retrieve": "iam.member.view", "create": "iam.override.configure"}

    def get_queryset(self):
        return self.scope_queryset(UserPermissionOverride.objects.order_by("-created_at"), "iam.member.view")

    def create(self, request):
        s = OverrideWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        membership = Membership.objects.filter(id=d.pop("membership_id")).first()
        if membership is None:
            raise serializers.ValidationError({"membership_id": ["Member not found."]})
        o = services.create_override(membership=membership, actor=self.authz, scope_id=d.pop("scope_id", None), **d)
        return Response(OverrideSerializer(o).data, status=201)
