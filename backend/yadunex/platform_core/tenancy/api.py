from rest_framework import mixins, serializers
from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView, TenantViewSet
from yadunex.platform_core.common.errors import NotFoundError

from . import services
from .models import Campus, Institute, Membership


class CampusSerializer(serializers.ModelSerializer):
    class Meta:
        model = Campus
        fields = [
            "id",
            "code",
            "name",
            "address",
            "timezone",
            "contact_email",
            "contact_phone",
            "status",
            "is_head_campus",
            "version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "is_head_campus", "version", "created_at", "updated_at"]


class CampusUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255, required=False)
    address = serializers.JSONField(required=False)
    timezone = serializers.CharField(max_length=64, required=False, allow_blank=True)
    contact_email = serializers.EmailField(required=False, allow_blank=True)
    contact_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    version = serializers.IntegerField(required=False)


class CampusViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "campus"
    campus_field = "id"
    serializer_class = CampusSerializer
    permission_map = {
        "list": "campus.campus.view",
        "retrieve": "campus.campus.view",
        "create": "campus.campus.create",
        "partial_update": "campus.campus.update",
    }

    def get_queryset(self):
        return self.scope_queryset(Campus.objects.order_by("name"), "campus.campus.view")

    def create(self, request):
        self.require("campus.campus.create", None)
        s = CampusSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        campus = services.create_campus(**s.validated_data)
        return Response(CampusSerializer(campus).data, status=201)

    def partial_update(self, request, pk=None):
        campus = self.get_object()
        self.require("campus.campus.update", campus.id)
        s = CampusUpdateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        campus = services.update_campus(campus, version=data.pop("version", None), **data)
        return Response(CampusSerializer(campus).data)


class CampusArchiveView(TenantAPIView):
    module_code = "campus"
    permission_map = {"post": "campus.campus.delete"}

    def post(self, request, pk):
        campus = Campus.objects.filter(id=pk).first()
        if campus is None or not self.authz.allows("campus.campus.view", campus.id):
            raise NotFoundError()
        self.require("campus.campus.delete", campus.id)
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            raise serializers.ValidationError({"reason": ["A reason is required."]})
        return Response(CampusSerializer(services.archive_campus(campus, reason=reason)).data)


class InstituteProfileView(TenantAPIView):
    module_code = "institute"
    permission_map = {"get": "institute.profile.view", "patch": "institute.profile.update"}
    EDITABLE = ("display_name", "branding", "default_locale", "default_timezone")

    def get(self, request):
        self.require(self.perm(), None)
        return Response(_institute_payload(Institute.objects.get(id=self.ctx.tenant_id)))

    def patch(self, request):
        from yadunex.platform_core.audit import services as audit

        self.require(self.perm(), None)
        inst = Institute.objects.get(id=self.ctx.tenant_id)
        unknown = set(request.data) - set(self.EDITABLE)
        if unknown:
            raise serializers.ValidationError({k: ["This field cannot be changed here."] for k in unknown})
        before = {k: getattr(inst, k) for k in self.EDITABLE}
        for k in self.EDITABLE:
            if k in request.data:
                setattr(inst, k, request.data[k])
        inst.save()
        audit.record(
            "institute.update",
            "tenancy.institute",
            inst.id,
            changes=audit.diff(before, {k: getattr(inst, k) for k in self.EDITABLE}),
        )
        return Response(_institute_payload(inst))


def _institute_payload(inst: Institute) -> dict:
    return {
        "id": str(inst.id),
        "slug": inst.slug,
        "legal_name": inst.legal_name,
        "display_name": inst.display_name,
        "institute_type": inst.institute_type,
        "status": inst.status,
        "branding": inst.branding,
        "default_locale": inst.default_locale,
        "default_timezone": inst.default_timezone,
        "default_currency": inst.default_currency,
    }


class MemberSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="invite_email", read_only=True)
    display_name = serializers.SerializerMethodField()
    roles = serializers.SerializerMethodField()

    class Meta:
        model = Membership
        fields = ["id", "email", "display_name", "member_type", "status", "primary_campus_id", "joined_at", "roles"]

    def get_display_name(self, obj):
        profile = getattr(obj, "profile", None)
        return profile.display_name if profile else ""

    def get_roles(self, obj):
        return [
            {
                "assignment_id": str(a.id),
                "role_code": a.role.code,
                "scope_type": a.scope_type,
                "scope_id": str(a.scope_id) if a.scope_id else None,
            }
            for a in obj.assignments.all()
            if a.valid_to is None
        ]


class InviteSerializer(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    member_type = serializers.ChoiceField(choices=Membership.MemberType.choices)
    primary_campus_id = serializers.UUIDField(required=False, allow_null=True)
    role_id = serializers.UUIDField(required=False, allow_null=True)
    scope_type = serializers.ChoiceField(
        choices=["institute", "campus", "org_unit", "program", "section", "subject_offering"],
        required=False,
        default="institute",
    )
    scope_id = serializers.UUIDField(required=False, allow_null=True)


class MemberViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "iam"
    campus_field = None
    serializer_class = MemberSerializer
    permission_map = {"list": "iam.member.view", "retrieve": "iam.member.view", "create": "iam.member.create"}

    def get_queryset(self):
        qs = Membership.objects.select_related("profile").prefetch_related("assignments__role").order_by("-created_at")
        return self.scope_queryset(qs, "iam.member.view")

    def create(self, request):
        from django.db import transaction

        from yadunex.platform_core.rbac import services as rbac
        from yadunex.platform_core.tenancy.models import Campus

        s = InviteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        campus_id = d.get("primary_campus_id")
        if campus_id and not Campus.objects.filter(id=campus_id).exists():
            raise serializers.ValidationError({"primary_campus_id": ["Campus not found."]})
        self.require("iam.member.create", campus_id if d.get("scope_type") == "campus" else campus_id)
        with transaction.atomic():
            membership, raw = services.create_invitation(
                email=d["email"],
                first_name=d["first_name"],
                last_name=d["last_name"],
                member_type=d["member_type"],
                invited_by=self.ctx.user_id,
                primary_campus_id=campus_id,
            )
            if d.get("role_id"):
                rbac.assign_role(
                    membership=membership,
                    role=rbac.get_role(d["role_id"]),
                    scope_type=d["scope_type"],
                    scope_id=d.get("scope_id"),
                    actor=self.authz,
                )
            services.send_invite(self.ctx.tenant_id, d["email"], raw)
        membership = self.get_queryset().get(id=membership.id)
        return Response(MemberSerializer(membership).data, status=201)


class MemberStatusView(TenantAPIView):
    module_code = "iam"
    permission_map = {"post": "iam.member.update"}

    def post(self, request, pk, status):
        self.require("iam.member.update", None)
        membership = Membership.objects.filter(id=pk).first()
        if membership is None:
            raise NotFoundError()
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            raise serializers.ValidationError({"reason": ["A reason is required."]})
        target = {
            "suspend": Membership.Status.SUSPENDED,
            "reactivate": Membership.Status.ACTIVE,
            "end": Membership.Status.ENDED,
        }[status]
        services.set_membership_status(membership, target, reason=reason)
        return Response(MemberSerializer(Membership.objects.get(id=pk)).data)
