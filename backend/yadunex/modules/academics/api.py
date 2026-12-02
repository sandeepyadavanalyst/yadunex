from rest_framework import mixins, serializers
from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView, TenantViewSet
from yadunex.platform_core.common.errors import NotFoundError
from yadunex.platform_core.rbac.scopes import ScopeTarget

from . import scoping, services, templates
from .models import (
    AcademicYear,
    CalendarEvent,
    Program,
    Room,
    Section,
    Subject,
    SubjectOffering,
    TeachingAssignment,
)


def _required(d, *fields):
    missing = {f: ["This field is required."] for f in fields if d.get(f) in (None, "")}
    if missing:
        raise serializers.ValidationError(missing)


# --- academic years ----------------------------------------------------------------------------------
class TermSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(max_length=64)
    sequence = serializers.IntegerField(read_only=True)
    start_date = serializers.DateField()
    end_date = serializers.DateField()


class YearSerializer(serializers.ModelSerializer):
    terms = TermSerializer(many=True, read_only=True)

    class Meta:
        model = AcademicYear
        fields = ["id", "label", "campus_id", "start_date", "end_date", "status", "terms"]


class YearWrite(serializers.Serializer):
    label = serializers.CharField(max_length=32)
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    campus_id = serializers.UUIDField(required=False, allow_null=True)
    terms = TermSerializer(many=True, required=False, default=list)


class AcademicYearViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "academics"
    catalog = True
    serializer_class = YearSerializer
    permission_map = {
        "list": "academics.year.view",
        "retrieve": "academics.year.view",
        "create": "academics.year.configure",
    }

    def get_queryset(self):
        return self.scope_queryset(
            AcademicYear.objects.prefetch_related("terms").order_by("-start_date"), "academics.year.view"
        )

    def create(self, request):
        s = YearWrite(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        self.require("academics.year.configure", d.get("campus_id"))
        year = services.create_year(
            label=d["label"],
            start_date=d["start_date"],
            end_date=d["end_date"],
            campus_id=d.get("campus_id"),
            terms=d["terms"],
        )
        return Response(YearSerializer(year).data, status=201)


class YearCommandView(TenantAPIView):
    module_code = "academics"
    permission_map = {"post": "academics.year.configure"}

    def post(self, request, pk, command):
        year = services.get(AcademicYear, pk)
        self.require("academics.year.configure", year.campus_id)
        if command == "make-current":
            services.set_current_year(year)
        else:  # add-term
            s = TermSerializer(data=request.data)
            s.is_valid(raise_exception=True)
            services.add_term(year, **s.validated_data)
        year.refresh_from_db()
        return Response(YearSerializer(year).data)


# --- programs & subjects -------------------------------------------------------------------------------
class ProgramSerializer(serializers.ModelSerializer):
    levels = serializers.SerializerMethodField()

    class Meta:
        model = Program
        fields = [
            "id",
            "code",
            "name",
            "org_unit_id",
            "program_type",
            "structure",
            "duration_levels",
            "total_credits",
            "status",
            "levels",
        ]

    def get_levels(self, obj):
        return [{"id": str(lv.id), "sequence": lv.sequence, "name": lv.name} for lv in obj.levels.all()]


class ProgramWrite(serializers.Serializer):
    org_unit_id = serializers.UUIDField()
    code = serializers.RegexField(r"^[A-Za-z0-9_-]{1,32}$")
    name = serializers.CharField(max_length=255)
    program_type = serializers.ChoiceField(Program.ProgramType.choices)
    structure = serializers.ChoiceField(Program.Structure.choices, default="annual")
    duration_levels = serializers.IntegerField(min_value=1, max_value=30)
    level_names = serializers.ListField(child=serializers.CharField(max_length=64), required=False)
    total_credits = serializers.DecimalField(max_digits=6, decimal_places=1, required=False, allow_null=True)


class ProgramViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "academics"
    catalog = True
    serializer_class = ProgramSerializer
    permission_map = {
        "list": "academics.program.view",
        "retrieve": "academics.program.view",
        "create": "academics.program.configure",
    }

    def get_queryset(self):
        return self.scope_queryset(
            Program.objects.prefetch_related("levels").order_by("code"), "academics.program.view"
        )

    def create(self, request):
        from yadunex.modules.department.services import get_unit, target_of

        s = ProgramWrite(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        unit = get_unit(d["org_unit_id"])
        self.require_target("academics.program.configure", target_of(unit))
        program = services.create_program(**d)
        return Response(ProgramSerializer(program).data, status=201)


class SubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = ["id", "code", "name", "subject_type", "credits", "org_unit_id", "status"]


class SubjectViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "academics"
    catalog = True
    serializer_class = SubjectSerializer
    permission_map = {
        "list": "academics.subject.view",
        "retrieve": "academics.subject.view",
        "create": "academics.subject.configure",
    }

    def get_queryset(self):
        return self.scope_queryset(Subject.objects.order_by("code"), "academics.subject.view")

    def create(self, request):
        s = SubjectSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        org_unit_id = request.data.get("org_unit_id")
        if org_unit_id:
            from yadunex.modules.department.services import get_unit, target_of

            self.require_target("academics.subject.configure", target_of(get_unit(org_unit_id)))
        else:
            self.require("academics.subject.configure")
        subject = services.create_subject(
            code=d["code"],
            name=d["name"],
            subject_type=d.get("subject_type", "theory"),
            credits=d.get("credits"),
            org_unit_id=org_unit_id,
        )
        return Response(SubjectSerializer(subject).data, status=201)


# --- rooms -----------------------------------------------------------------------------------------------
class RoomSerializer(serializers.ModelSerializer):
    campus_id = serializers.UUIDField()

    class Meta:
        model = Room
        fields = ["id", "campus_id", "code", "name", "capacity", "room_type", "status"]


class RoomViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "academics"
    campus_field = "campus_id"
    serializer_class = RoomSerializer
    permission_map = {
        "list": "academics.room.view",
        "retrieve": "academics.room.view",
        "create": "academics.room.configure",
    }

    def get_queryset(self):
        return self.scope_queryset(Room.objects.order_by("code"), "academics.room.view")

    def create(self, request):
        s = RoomSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        self.require("academics.room.configure", d["campus_id"])
        return Response(RoomSerializer(services.create_room(**d)).data, status=201)


# --- sections & offerings ----------------------------------------------------------------------------------
class SectionSerializer(serializers.ModelSerializer):
    program_id = serializers.UUIDField(source="program_level.program_id", read_only=True)
    program_level = serializers.CharField(source="program_level.name", read_only=True)
    academic_year = serializers.CharField(source="academic_year.label", read_only=True)

    class Meta:
        model = Section
        fields = [
            "id",
            "name",
            "campus_id",
            "academic_year_id",
            "academic_year",
            "program_id",
            "program_level_id",
            "program_level",
            "capacity",
            "class_teacher_id",
            "default_room_id",
            "status",
        ]


class SectionWrite(serializers.Serializer):
    campus_id = serializers.UUIDField(required=False)
    academic_year_id = serializers.UUIDField(required=False)
    program_level_id = serializers.UUIDField(required=False)
    name = serializers.CharField(max_length=64, required=False)
    capacity = serializers.IntegerField(min_value=0, max_value=10000, required=False)
    class_teacher_id = serializers.UUIDField(required=False, allow_null=True)
    default_room_id = serializers.UUIDField(required=False, allow_null=True)


class SectionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "academics"
    serializer_class = SectionSerializer
    permission_map = {
        "list": "academics.section.view",
        "retrieve": "academics.section.view",
        "create": "academics.section.create",
        "partial_update": "academics.section.update",
    }
    FILTERS = {
        "academic_year_id": "academic_year_id",
        "program_id": "program_level__program_id",
        "program_level_id": "program_level_id",
        "campus_id": "campus_id",
    }

    def get_queryset(self):
        qs = Section.objects.select_related("program_level", "academic_year").order_by(
            "program_level__program__code", "program_level__sequence", "name"
        )
        for param, lookup in self.FILTERS.items():
            if v := self.request.query_params.get(param):
                qs = qs.filter(**{lookup: v})
        visible = scoping.visible_sections(self.authz, "academics.section.view", qs)
        if visible is None:
            from yadunex.platform_core.common.errors import PermissionDeniedError

            raise PermissionDeniedError()
        if campus := self.request.headers.get("X-Campus-Id"):  # narrows, never widens
            try:
                visible = visible.filter(campus_id=campus)
            except Exception:  # noqa: BLE001 - malformed id → empty result
                visible = visible.none()
        return visible

    def create(self, request):
        from .models import ProgramLevel

        s = SectionWrite(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        _required(d, "campus_id", "academic_year_id", "program_level_id", "name")
        level = ProgramLevel.objects.select_related("program__org_unit").filter(id=d["program_level_id"]).first()
        if level is None:
            raise serializers.ValidationError({"program_level_id": ["Not found."]})
        target = ScopeTarget(
            campus_id=str(d["campus_id"]), org_unit_path=level.program.org_unit.path, program_id=str(level.program_id)
        )
        self.require_target("academics.section.create", target)
        section = services.create_section(**d)
        return Response(SectionSerializer(section).data, status=201)

    def partial_update(self, request, pk=None):
        section = self.get_object()
        self.require_target("academics.section.update", scoping.section_of(section))
        s = SectionWrite(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        fields = {
            k: v
            for k, v in s.validated_data.items()
            if k in ("name", "capacity", "class_teacher_id", "default_room_id")
        }
        return Response(SectionSerializer(services.update_section(section, **fields)).data)


class OfferingSerializer(serializers.ModelSerializer):
    subject = SubjectSerializer(read_only=True)
    section = serializers.CharField(source="section.name", read_only=True)
    teachers = serializers.SerializerMethodField()

    class Meta:
        model = SubjectOffering
        fields = ["id", "section_id", "section", "subject", "term_id", "weekly_periods", "campus_id", "teachers"]

    def get_teachers(self, obj):
        return [
            {"assignment_id": str(t.id), "membership_id": str(t.membership_id), "role": t.role}
            for t in obj.teaching.all()
            if t.valid_to is None
        ]


class OfferingWrite(serializers.Serializer):
    subject_id = serializers.UUIDField()
    term_id = serializers.UUIDField(required=False, allow_null=True)
    weekly_periods = serializers.IntegerField(min_value=0, max_value=60, default=0)


class SectionOfferingsView(TenantAPIView):
    module_code = "academics"
    permission_map = {"get": "academics.offering.view", "post": "academics.offering.create"}

    def _section(self, pk) -> Section:
        section = Section.objects.select_related("program_level__program__org_unit").filter(id=pk).first()
        # Same visibility rule as the section list (direct coverage or a visible offering).
        if section is None or not scoping.can_see_section(self.authz, "academics.section.view", section):
            raise NotFoundError()
        return section

    def get(self, request, pk):
        section = self._section(pk)
        qs = (
            SubjectOffering.objects.filter(section=section)
            .select_related("subject", "section")
            .prefetch_related("teaching")
        )
        visible = OfferingViewSet.visible(self, qs)
        return Response({"data": OfferingSerializer(visible, many=True).data})

    def post(self, request, pk):
        section = self._section(pk)
        self.require_target("academics.offering.create", scoping.section_of(section))
        s = OfferingWrite(data=request.data)
        s.is_valid(raise_exception=True)
        offering = services.add_offering(section, **s.validated_data)
        return Response(OfferingSerializer(offering).data, status=201)


class OfferingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "academics"
    scope_fields = scoping.OFFERING_FIELDS
    serializer_class = OfferingSerializer
    permission_map = {
        "list": "academics.offering.view",
        "retrieve": "academics.offering.view",
        "destroy": "academics.offering.delete",
    }

    @staticmethod
    def visible(view, qs):
        from yadunex.platform_core.rbac.authorizer import ALL, NONE

        f = view.authz.query_filter("academics.offering.view", scoping.OFFERING_FIELDS)
        return qs.none() if f == NONE else qs if f == ALL else qs.filter(f).distinct()

    def get_queryset(self):
        qs = (
            SubjectOffering.objects.select_related("subject", "section")
            .prefetch_related("teaching")
            .order_by("section__name", "subject__code")
        )
        if v := self.request.query_params.get("section_id"):
            qs = qs.filter(section_id=v)
        return self.scope_queryset(qs, "academics.offering.view")

    def destroy(self, request, pk=None):
        offering = self.get_object()
        self.require_target("academics.offering.delete", scoping.offering_of(offering))
        services.remove_offering(offering)
        return Response(status=204)


class TeachingSerializer(serializers.ModelSerializer):
    subject = serializers.CharField(source="offering.subject.name", read_only=True)
    section = serializers.CharField(source="offering.section.name", read_only=True)
    section_id = serializers.UUIDField(source="offering.section_id", read_only=True)

    class Meta:
        model = TeachingAssignment
        fields = [
            "id",
            "offering_id",
            "membership_id",
            "role",
            "valid_from",
            "valid_to",
            "subject",
            "section",
            "section_id",
        ]


class TeachingWrite(serializers.Serializer):
    offering_id = serializers.UUIDField()
    membership_id = serializers.UUIDField()
    role = serializers.ChoiceField(TeachingAssignment.Role.choices, default="primary")


class TeachingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "academics"
    scope_fields = scoping.TEACHING_FIELDS
    serializer_class = TeachingSerializer
    permission_map = {
        "list": "academics.teaching.view",
        "retrieve": "academics.teaching.view",
        "create": "academics.teaching.assign",
    }

    def get_queryset(self):
        qs = TeachingAssignment.objects.select_related("offering__subject", "offering__section").order_by("-valid_from")
        if self.request.query_params.get("active", "1") == "1":
            qs = qs.filter(valid_to__isnull=True)
        if v := self.request.query_params.get("membership_id"):
            qs = qs.filter(membership_id=v)
        return self.scope_queryset(qs, "academics.teaching.view")

    def create(self, request):
        s = TeachingWrite(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        offering = (
            SubjectOffering.objects.select_related("section__program_level__program__org_unit")
            .filter(id=d["offering_id"])
            .first()
        )
        if offering is None:
            raise serializers.ValidationError({"offering_id": ["Not found."]})
        self.require_target("academics.teaching.assign", scoping.offering_of(offering))
        ta = services.assign_teacher(offering, membership_id=d["membership_id"], role=d["role"])
        return Response(TeachingSerializer(ta).data, status=201)


class TeachingEndView(TenantAPIView):
    module_code = "academics"
    permission_map = {"post": "academics.teaching.assign"}

    def post(self, request, pk):
        ta = (
            TeachingAssignment.objects.select_related(
                "offering__section__program_level__program__org_unit", "membership"
            )
            .filter(id=pk)
            .first()
        )
        if ta is None:
            raise NotFoundError()
        self.require_target("academics.teaching.assign", scoping.offering_of(ta.offering))
        return Response(TeachingSerializer(services.end_teaching(ta)).data)


class MyTeachingView(TenantAPIView):
    """What the signed-in teacher teaches (drives the faculty "My day" view)."""

    module_code = "academics"
    permission_map = {"get": "academics.teaching.view"}

    def get(self, request):
        rows = TeachingAssignment.objects.filter(
            membership_id=self.ctx.membership_id, valid_to__isnull=True
        ).select_related("offering__subject", "offering__section")
        return Response({"data": TeachingSerializer(rows, many=True).data})


# --- calendar ------------------------------------------------------------------------------------------
class EventSerializer(serializers.ModelSerializer):
    academic_year_id = serializers.UUIDField()
    campus_id = serializers.UUIDField(required=False, allow_null=True)

    class Meta:
        model = CalendarEvent
        fields = ["id", "academic_year_id", "campus_id", "title", "event_type", "start_date", "end_date", "description"]


class CalendarViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "academics"
    catalog = True
    serializer_class = EventSerializer
    permission_map = {
        "list": "academics.calendar.view",
        "retrieve": "academics.calendar.view",
        "create": "academics.calendar.configure",
    }

    def get_queryset(self):
        qs = CalendarEvent.objects.order_by("start_date")
        if v := self.request.query_params.get("academic_year_id"):
            qs = qs.filter(academic_year_id=v)
        return self.scope_queryset(qs, "academics.calendar.view")

    def create(self, request):
        s = EventSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        self.require("academics.calendar.configure", d.get("campus_id"))
        return Response(EventSerializer(services.create_event(**d)).data, status=201)


# --- templates -------------------------------------------------------------------------------------------
class TemplateListView(TenantAPIView):
    module_code = "institute"
    permission_map = {"get": "academics.template.configure"}

    def get(self, request):
        self.require("academics.template.configure")
        return Response({"data": templates.describe()})


class TemplateApplyView(TenantAPIView):
    """Applying a template enables the academic modules itself, so it is guarded by an always-on module."""

    module_code = "institute"
    permission_map = {"post": "academics.template.configure"}

    def post(self, request):
        self.require("academics.template.configure")
        code = serializers.ChoiceField(list(templates.TEMPLATES)).run_validation(request.data.get("template"))
        create_sections = bool(request.data.get("create_sections", True))
        return Response(templates.apply_template(code, create_sections=create_sections), status=201)


class TeacherDirectoryView(TenantAPIView):
    """Minimal directory (name + id) of active faculty/staff for teacher pickers. Exposes nothing beyond what
    someone who assigns teachers or class teachers needs; full member records stay behind iam.member.view."""

    module_code = "academics"
    permission_map = {"get": "academics.teaching.assign"}

    def get(self, request):
        from yadunex.platform_core.common.errors import PermissionDeniedError
        from yadunex.platform_core.tenancy.models import Membership

        if not (
            self.authz.allows_anywhere("academics.teaching.assign")
            or self.authz.allows_anywhere("academics.section.update")
        ):
            raise PermissionDeniedError()
        rows = (
            Membership.objects.filter(status="active", member_type__in=["faculty", "staff"])
            .select_related("profile")
            .order_by("profile__first_name")
        )
        return Response(
            {
                "data": [
                    {
                        "membership_id": str(m.id),
                        "member_type": m.member_type,
                        "display_name": m.profile.display_name if hasattr(m, "profile") else "",
                    }
                    for m in rows
                ]
            }
        )
