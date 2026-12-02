from django.db.models import Count, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from rest_framework import mixins, serializers
from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantViewSet
from yadunex.platform_core.rbac.scopes import ScopeTarget

from . import services
from .models import FacultyProfile, StaffProfile


def _teaching_load():
    from yadunex.modules.academics.models import TeachingAssignment

    active = (
        TeachingAssignment.objects.filter(membership_id=OuterRef("membership_id"), valid_to__isnull=True)
        .values("membership_id")
        .annotate(n=Count("id"))
        .values("n")
    )
    return Coalesce(Subquery(active, output_field=IntegerField()), 0)


def _person(m) -> dict:
    p = getattr(m, "profile", None)
    return {
        "membership_id": str(m.id),
        "display_name": p.display_name if p else "",
        "email": m.invite_email,
        "status": m.status,
    }


class FacultyIn(serializers.Serializer):
    membership_id = serializers.UUIDField(required=False, allow_null=True)
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    first_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    campus_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)
    org_unit_id = serializers.UUIDField(required=False, allow_null=True)
    designation = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    joined_on = serializers.DateField(required=False, allow_null=True)


class FacultyViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    """Colleague directory: readable by anyone holding the view permission anywhere; writes are campus-checked."""

    module_code = "faculty"
    catalog = True
    permission_map = {
        "list": "faculty.profile.view",
        "retrieve": "faculty.profile.view",
        "create": "faculty.profile.create",
        "partial_update": "faculty.profile.update",
    }

    def get_queryset(self):
        qs = (
            FacultyProfile.objects.select_related("membership__profile", "primary_org_unit")
            .prefetch_related("allocations")
            .annotate(teaching_load=_teaching_load())
            .order_by("membership__profile__first_name")
        )
        qp = self.request.query_params
        if v := qp.get("campus_id"):
            qs = qs.filter(allocations__campus_id=v)
        if v := qp.get("org_unit_id"):
            qs = qs.filter(primary_org_unit_id=v)
        if q := qp.get("q", "").strip():
            qs = qs.filter(Q(membership__profile__first_name__icontains=q) | Q(employee_no__icontains=q))
        return self.scope_queryset(qs.distinct(), "faculty.profile.view")

    def _payload(self, f: FacultyProfile) -> dict:
        return {
            "id": str(f.id),
            "employee_no": f.employee_no,
            "designation": f.designation,
            "status": f.status,
            "org_unit": f.primary_org_unit.name if f.primary_org_unit else None,
            "joined_on": f.joined_on,
            "campus_ids": [str(a.campus_id) for a in f.allocations.all()],
            "teaching_load": getattr(f, "teaching_load", None),
            **_person(f.membership),
        }

    def list(self, request):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response([self._payload(f) for f in page])

    def retrieve(self, request, pk=None):
        return Response(self._payload(self.get_object()))

    def create(self, request):
        s = FacultyIn(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        for c in d["campus_ids"]:
            self.require("faculty.profile.create", c)
        profile, raw = services.create_faculty(invited_by=self.ctx.user_id, **d)
        if raw:
            from yadunex.platform_core.tenancy.services import send_invite

            send_invite(self.ctx.tenant_id, d["email"], raw)
        return Response(self._payload(self.get_queryset().get(id=profile.id)), status=201)

    def partial_update(self, request, pk=None):
        f = self.get_object()
        for a in f.allocations.all():
            self.require("faculty.profile.update", a.campus_id)
        if "campus_ids" in request.data:
            ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False).run_validation(
                request.data["campus_ids"]
            )
            for c in ids:
                self.require("faculty.profile.update", c)
            services.set_allocations(f, ids)
        if "designation" in request.data:
            f.designation = str(request.data["designation"])[:128]
            f.save(update_fields=["designation", "updated_at"])
        return Response(self._payload(self.get_queryset().get(id=f.id)))


class StaffIn(serializers.Serializer):
    membership_id = serializers.UUIDField(required=False, allow_null=True)
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    first_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    campus_id = serializers.UUIDField(required=False, allow_null=True)
    org_unit_id = serializers.UUIDField(required=False, allow_null=True)
    designation = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    reports_to_id = serializers.UUIDField(required=False, allow_null=True)
    joined_on = serializers.DateField(required=False, allow_null=True)


class StaffViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "staff"
    catalog = True
    permission_map = {"list": "staff.profile.view", "retrieve": "staff.profile.view", "create": "staff.profile.create"}

    def get_queryset(self):
        qs = StaffProfile.objects.select_related("membership__profile", "org_unit").order_by(
            "membership__profile__first_name"
        )
        if v := self.request.query_params.get("campus_id"):
            qs = qs.filter(campus_id=v)
        return self.scope_queryset(qs, "staff.profile.view")

    def _payload(self, s: StaffProfile) -> dict:
        return {
            "id": str(s.id),
            "employee_no": s.employee_no,
            "designation": s.designation,
            "status": s.status,
            "org_unit": s.org_unit.name if s.org_unit else None,
            "campus_id": str(s.campus_id) if s.campus_id else None,
            "reports_to_id": str(s.reports_to_id) if s.reports_to_id else None,
            **_person(s.membership),
        }

    def list(self, request):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response([self._payload(s) for s in page])

    def retrieve(self, request, pk=None):
        return Response(self._payload(self.get_object()))

    def create(self, request):
        s = StaffIn(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        self.require_target("staff.profile.create", ScopeTarget.of_campus(d.get("campus_id")))
        profile, raw = services.create_staff(invited_by=self.ctx.user_id, **d)
        if raw:
            from yadunex.platform_core.tenancy.services import send_invite

            send_invite(self.ctx.tenant_id, d["email"], raw)
        return Response(self._payload(profile), status=201)
