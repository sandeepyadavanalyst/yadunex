from rest_framework import mixins, serializers
from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView, TenantViewSet
from yadunex.platform_core.common.errors import NotFoundError
from yadunex.platform_core.rbac.authorizer import ALL, NONE

from . import services
from .models import PeriodTemplate, TimetableSlot, TimetableVersion

SLOT_FIELDS = {
    "campus": "version__campus_id",
    "org_unit": "section__program_level__program__org_unit__path",
    "program": "section__program_level__program_id",
    "section": "section_id",
    "subject_offering": "offering_id",
}


class PeriodSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    sequence = serializers.IntegerField(read_only=True)
    name = serializers.CharField(max_length=32)
    start_time = serializers.TimeField()
    end_time = serializers.TimeField()
    is_break = serializers.BooleanField(default=False)


class PeriodTemplateSerializer(serializers.ModelSerializer):
    periods = PeriodSerializer(many=True, read_only=True)

    class Meta:
        model = PeriodTemplate
        fields = ["id", "campus_id", "name", "working_days", "periods"]


class PeriodTemplateWrite(serializers.Serializer):
    campus_id = serializers.UUIDField()
    name = serializers.CharField(max_length=64)
    working_days = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=7), default=[1, 2, 3, 4, 5]
    )
    periods = PeriodSerializer(many=True)


class PeriodTemplateViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "timetable"
    campus_field = "campus_id"
    serializer_class = PeriodTemplateSerializer
    permission_map = {
        "list": "timetable.timetable.view",
        "retrieve": "timetable.timetable.view",
        "create": "timetable.timetable.update",
    }

    def get_queryset(self):
        return self.scope_queryset(
            PeriodTemplate.objects.prefetch_related("periods").order_by("name"), "timetable.timetable.view"
        )

    def create(self, request):
        s = PeriodTemplateWrite(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        self.require("timetable.timetable.update", d["campus_id"])
        tpl = services.create_period_template(**d)
        return Response(PeriodTemplateSerializer(tpl).data, status=201)


class VersionSerializer(serializers.ModelSerializer):
    academic_year = serializers.CharField(source="academic_year.label", read_only=True)
    period_template = PeriodTemplateSerializer(read_only=True)

    class Meta:
        model = TimetableVersion
        fields = [
            "id",
            "name",
            "campus_id",
            "academic_year_id",
            "academic_year",
            "term_id",
            "status",
            "published_at",
            "period_template",
        ]


class VersionWrite(serializers.Serializer):
    campus_id = serializers.UUIDField()
    academic_year_id = serializers.UUIDField()
    period_template_id = serializers.UUIDField()
    name = serializers.CharField(max_length=128)
    term_id = serializers.UUIDField(required=False, allow_null=True)


class VersionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    """Versions are visible to anyone who may view ANY lesson of that campus; the lessons inside are filtered
    per record (a teacher sees only their own sections / subjects)."""

    module_code = "timetable"
    serializer_class = VersionSerializer
    permission_map = {
        "list": "timetable.timetable.view",
        "retrieve": "timetable.timetable.view",
        "create": "timetable.timetable.update",
    }

    def get_queryset(self):
        qs = (
            TimetableVersion.objects.select_related("academic_year", "period_template")
            .prefetch_related("period_template__periods")
            .order_by("-created_at")
        )
        if v := self.request.query_params.get("status"):
            qs = qs.filter(status=v)
        visible_slots = self.authz.query_filter("timetable.timetable.view", SLOT_FIELDS)
        campus_only = self.authz.query_filter("timetable.timetable.view", {"campus": "campus_id"})
        if visible_slots == NONE:
            if not self.authz.has_any_allow("timetable.timetable.view"):
                from yadunex.platform_core.common.errors import PermissionDeniedError

                raise PermissionDeniedError()
            return qs.none()
        if visible_slots == ALL:
            return qs
        campuses = set(TimetableSlot.objects.filter(visible_slots).values_list("version__campus_id", flat=True))
        q = qs.filter(campus_id__in=campuses)
        if campus_only not in (NONE, ALL):
            q = q | qs.filter(campus_only)
        return q.distinct()

    def create(self, request):
        s = VersionWrite(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        self.require("timetable.timetable.update", d["campus_id"])
        return Response(VersionSerializer(services.create_version(**d)).data, status=201)


def _version(view, pk) -> TimetableVersion:
    v = VersionViewSet.get_queryset(view).filter(id=pk).first() if hasattr(view, "authz") else None
    if v is None:
        raise NotFoundError()
    return v


class VersionCommandView(TenantAPIView):
    module_code = "timetable"
    permission_map = {"post": "timetable.timetable.update"}

    def post(self, request, pk, command):
        v = _version(self, pk)
        if command == "publish":
            self.require("timetable.timetable.publish", v.campus_id)
            return Response(VersionSerializer(services.publish(v)).data)
        self.require("timetable.timetable.update", v.campus_id)
        name = serializers.CharField(max_length=128).run_validation(request.data.get("name") or f"{v.name} (copy)")
        return Response(VersionSerializer(services.copy_version(v, name=name)).data, status=201)


class SlotInput(serializers.Serializer):
    day_of_week = serializers.IntegerField(min_value=1, max_value=7)
    period_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    offering_id = serializers.UUIDField()
    teacher_id = serializers.UUIDField(required=False, allow_null=True)
    room_id = serializers.UUIDField(required=False, allow_null=True)


class SlotsWrite(serializers.Serializer):
    replace_section_ids = serializers.ListField(child=serializers.UUIDField(), required=False, default=list)
    slots = SlotInput(many=True)


class VersionSlotsView(TenantAPIView):
    module_code = "timetable"
    permission_map = {"get": "timetable.timetable.view", "put": "timetable.timetable.update"}

    def get(self, request, pk):
        v = _version(self, pk)
        visible = self.authz.query_filter("timetable.timetable.view", SLOT_FIELDS)
        qp = request.query_params
        rows = services.grid(
            v, section_id=qp.get("section_id"), teacher_id=qp.get("teacher_id"), room_id=qp.get("room_id")
        )
        if visible != ALL:
            allowed = set(
                map(str, TimetableSlot.objects.filter(version=v).filter(visible).values_list("id", flat=True))
            )
            rows = [r for r in rows if r["id"] in allowed]
        return Response({"data": rows})

    def put(self, request, pk):
        v = _version(self, pk)
        self.require("timetable.timetable.update", v.campus_id)
        s = SlotsWrite(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        result = services.save_slots(v, [dict(x) for x in d["slots"]], replace_section_ids=d["replace_section_ids"])
        return Response(result)


class MyTimetableView(TenantAPIView):
    """The signed-in teacher's lessons across every published timetable (all campuses)."""

    module_code = "timetable"
    permission_map = {"get": "timetable.timetable.view"}

    def get(self, request):
        out = []
        for v in TimetableVersion.objects.filter(
            status="published", slots__teacher_id=self.ctx.membership_id
        ).distinct():
            for row in services.grid(v, teacher_id=self.ctx.membership_id):
                out.append({**row, "version": v.name, "campus_id": str(v.campus_id)})
        out.sort(key=lambda r: (r["day_of_week"], r["start_time"]))
        return Response({"data": out})
