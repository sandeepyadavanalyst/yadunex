from django.db.models import Q
from rest_framework import mixins, serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from yadunex.platform_core.common.api import ContextCleanupMixin, TenantAPIView, TenantViewSet
from yadunex.platform_core.common.context import tenant_context
from yadunex.platform_core.common.errors import NotFoundError
from yadunex.platform_core.common.request_context import get_request_meta
from yadunex.platform_core.rbac.scopes import ScopeTarget

from . import services
from .models import AdmissionCycle, Application

APP_FIELDS = {
    "campus": "campus_id",
    "program": "program_level__program_id",
    "org_unit": "program_level__program__org_unit__path",
}


def app_target(app: Application) -> ScopeTarget:
    program = app.program_level.program
    return ScopeTarget(campus_id=str(app.campus_id), org_unit_path=program.org_unit.path, program_id=str(program.id))


class CycleSerializer(serializers.ModelSerializer):
    academic_year = serializers.CharField(source="academic_year.label", read_only=True)
    accepting = serializers.SerializerMethodField()

    class Meta:
        model = AdmissionCycle
        fields = [
            "id",
            "name",
            "academic_year_id",
            "academic_year",
            "campus_id",
            "status",
            "opens_on",
            "closes_on",
            "program_level_ids",
            "form_fields",
            "public",
            "accepting",
        ]

    def get_accepting(self, obj):
        return services.is_accepting(obj)


class CycleWrite(serializers.Serializer):
    name = serializers.CharField(max_length=128)
    academic_year_id = serializers.UUIDField()
    campus_id = serializers.UUIDField(required=False, allow_null=True)
    opens_on = serializers.DateField()
    closes_on = serializers.DateField()
    program_level_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)
    form_fields = serializers.ListField(child=serializers.DictField(), required=False, default=list)
    public = serializers.BooleanField(default=True)


class CycleViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "admissions"
    catalog = True
    serializer_class = CycleSerializer
    permission_map = {
        "list": "admissions.cycle.view",
        "retrieve": "admissions.cycle.view",
        "create": "admissions.cycle.configure",
    }

    def get_queryset(self):
        return self.scope_queryset(
            AdmissionCycle.objects.select_related("academic_year").order_by("-opens_on"), "admissions.cycle.view"
        )

    def create(self, request):
        s = CycleWrite(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        self.require("admissions.cycle.configure", d.get("campus_id"))
        return Response(CycleSerializer(services.create_cycle(**d)).data, status=201)


class CycleStatusView(TenantAPIView):
    module_code = "admissions"
    permission_map = {"post": "admissions.cycle.configure"}

    def post(self, request, pk, status):
        cycle = AdmissionCycle.objects.filter(id=pk).first()
        if cycle is None:
            raise NotFoundError()
        self.require("admissions.cycle.configure", cycle.campus_id)
        return Response(CycleSerializer(services.set_cycle_status(cycle, status)).data)


class GuardianIn(serializers.Serializer):
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    relationship = serializers.ChoiceField(
        ["mother", "father", "legal_guardian", "grandparent", "sibling", "other"], default="other"
    )


class ApplicationIn(serializers.Serializer):
    program_level_id = serializers.UUIDField()
    campus_id = serializers.UUIDField(required=False, allow_null=True)
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    gender = serializers.CharField(max_length=16, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    guardians = GuardianIn(many=True, required=False, default=list, max_length=4)
    form_data = serializers.DictField(required=False, default=dict)


class ApplicationSerializer(serializers.ModelSerializer):
    cycle = serializers.CharField(source="cycle.name", read_only=True)
    program_level = serializers.CharField(source="program_level.name", read_only=True)
    offered_section = serializers.CharField(source="offered_section.name", read_only=True, default=None)

    class Meta:
        model = Application
        fields = [
            "id",
            "application_no",
            "status",
            "cycle_id",
            "cycle",
            "campus_id",
            "program_level_id",
            "program_level",
            "first_name",
            "last_name",
            "date_of_birth",
            "gender",
            "email",
            "phone",
            "guardians",
            "form_data",
            "source",
            "offered_section_id",
            "offered_section",
            "student_id",
            "decision_note",
            "created_at",
        ]


class ApplicationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "admissions"
    scope_fields = APP_FIELDS
    serializer_class = ApplicationSerializer
    permission_map = {
        "list": "admissions.application.view",
        "retrieve": "admissions.application.view",
        "create": "admissions.application.create",
    }

    def get_queryset(self):
        qs = Application.objects.select_related(
            "cycle", "program_level__program__org_unit", "offered_section"
        ).order_by("-created_at")
        qp = self.request.query_params
        for f in ("status", "cycle_id", "program_level_id"):
            if v := qp.get(f):
                qs = qs.filter(**{f: v})
        if q := qp.get("q", "").strip():
            qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(application_no__icontains=q))
        return self.scope_queryset(qs, "admissions.application.view")

    def create(self, request):
        cycle = AdmissionCycle.objects.filter(id=request.data.get("cycle_id")).first()
        if cycle is None:
            raise serializers.ValidationError({"cycle_id": ["Not found."]})
        s = ApplicationIn(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        self.require("admissions.application.create", cycle.campus_id or d.get("campus_id"))
        app = services.submit(cycle, source="staff", **d)
        return Response(ApplicationSerializer(app).data, status=201)


def _id_list(value) -> list[str]:
    if value in (None, ""):
        return []
    return [str(v) for v in serializers.ListField(child=serializers.UUIDField()).run_validation(value)]


class ApplicationActionView(TenantAPIView):
    module_code = "admissions"
    permission_map = {"post": "admissions.application.update"}
    PERMS = {
        "review": "admissions.application.update",
        "offer": "admissions.application.approve",
        "accept": "admissions.application.update",
        "reject": "admissions.application.approve",
        "withdraw": "admissions.application.update",
        "enroll": "admissions.application.approve",
    }

    def post(self, request, pk, action):
        app = Application.objects.select_related("program_level__program__org_unit", "cycle").filter(id=pk).first()
        if app is None or not self.authz.allows("admissions.application.view", target=app_target(app)):
            raise NotFoundError()
        self.require_target(self.PERMS[action], app_target(app))
        if action == "enroll":
            self.require_target("students.student.create", ScopeTarget.of_campus(app.campus_id))
            app, invitations = services.enroll(
                app,
                decided_by=self.ctx.user_id,
                invite_guardians=bool(request.data.get("invite_guardians", True)),
                confirm_guardian_ids=_id_list(request.data.get("confirm_guardian_ids")),
            )
            from yadunex.platform_core.tenancy.services import send_invite

            for email, raw in invitations:
                send_invite(self.ctx.tenant_id, email, raw)
        else:
            app = services.transition(
                app,
                action,
                decided_by=self.ctx.user_id,
                note=str(request.data.get("note", "")),
                section_id=request.data.get("section_id"),
            )
        return Response(ApplicationSerializer(app).data)


# --- public (unauthenticated) ----------------------------------------------------------------------
class _Public(ContextCleanupMixin, APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class PublicCyclesView(_Public):
    """Open admission cycles of an institute, for its public application page."""

    def get(self, request, slug):
        from yadunex.modules.academics.models import ProgramLevel
        from yadunex.platform_core.tenancy.models import Campus

        inst = services.public_institute(slug)
        with tenant_context(inst.id):
            cycles = [c for c in AdmissionCycle.objects.filter(public=True, status="open") if services.is_accepting(c)]
            levels = {
                str(lv.id): f"{lv.program.name} — {lv.name}" for lv in ProgramLevel.objects.select_related("program")
            }
            campuses = [{"id": str(c.id), "name": c.name} for c in Campus.objects.filter(status="active")]
            return Response(
                {
                    "institute": {"name": inst.display_name, "branding": inst.branding},
                    "campuses": campuses,
                    "cycles": [
                        {
                            "id": str(c.id),
                            "name": c.name,
                            "campus_id": str(c.campus_id) if c.campus_id else None,
                            "closes_on": c.closes_on,
                            "form_fields": c.form_fields,
                            "levels": [{"id": i, "name": levels.get(i, "")} for i in c.program_level_ids],
                        }
                        for c in cycles
                    ],
                }
            )


class PublicApplyView(_Public):
    def post(self, request, slug, cycle_id):
        inst = services.public_institute(slug)
        s = ApplicationIn(data=request.data)
        s.is_valid(raise_exception=True)
        with tenant_context(inst.id):
            cycle = AdmissionCycle.objects.filter(id=cycle_id, public=True).first()
            if cycle is None:
                raise NotFoundError()
            app = services.submit(cycle, source="public", ip=get_request_meta().ip, **s.validated_data)
            return Response({"application_no": app.application_no, "status": app.status}, status=201)


class ApplicationStatsView(TenantAPIView):
    """Pipeline figures over the applications the caller may see."""

    module_code = "admissions"
    permission_map = {"get": "admissions.application.view"}
    scope_fields = APP_FIELDS

    def get(self, request):
        from datetime import timedelta

        from django.db.models import Count
        from django.db.models.functions import TruncWeek
        from django.utils import timezone

        qs = self.scope_queryset(Application.objects.all(), "admissions.application.view")
        since = timezone.now() - timedelta(weeks=8)
        weekly = (
            qs.filter(created_at__gte=since)
            .annotate(w=TruncWeek("created_at"))
            .values("w")
            .annotate(n=Count("id"))
            .order_by("w")
        )
        by_status = {r["status"]: r["n"] for r in qs.values("status").annotate(n=Count("id")).order_by()}
        return Response(
            {
                "by_status": by_status,
                "awaiting_review": by_status.get("submitted", 0) + by_status.get("under_review", 0),
                "received_by_week": [{"week": r["w"].date().isoformat(), "value": r["n"]} for r in weekly],
            }
        )
