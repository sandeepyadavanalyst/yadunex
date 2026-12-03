from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from yadunex.modules.academics.models import AcademicYear, Section, SubjectOffering
from yadunex.modules.academics.scoping import (
    OFFERING_FIELDS,
    can_see_section,
    offering_of,
    section_of,
    visible_sections,
)
from yadunex.modules.students import scoping as student_scoping
from yadunex.modules.students.models import Student
from yadunex.platform_core.common.api import TenantAPIView
from yadunex.platform_core.common.errors import NotFoundError, PermissionDeniedError
from yadunex.platform_core.configuration import services as config
from yadunex.platform_core.rbac.authorizer import ALL, NONE

from . import services
from .models import AttendanceMark, AttendanceSession

SECTION_SELECT = ("program_level__program__org_unit", "academic_year")


class _Attendance(TenantAPIView):
    module_code = "attendance"

    def target(self, section, offering=None):
        return offering_of(offering) if offering else section_of(section)

    def can(self, code, section, offering=None) -> bool:
        return self.authz.allows(code, target=self.target(section, offering))

    def section(self, pk) -> Section:
        s = Section.objects.select_related(*SECTION_SELECT).filter(id=pk).first()
        if s is None or not can_see_section(self.authz, "attendance.record.view", s):
            raise NotFoundError()  # no existence oracle
        return s

    def _offering_filter(self, code):
        f = self.authz.query_filter(code, OFFERING_FIELDS)
        from django.db.models import Q

        return Q() if f == ALL else (Q(pk__in=[]) if f == NONE else f)


class RegisterQuery(serializers.Serializer):
    section_id = serializers.UUIDField()
    date = serializers.DateField()
    offering_id = serializers.UUIDField(required=False, allow_null=True)
    period = serializers.IntegerField(required=False, min_value=0, max_value=20, default=0)


class RegisterView(_Attendance):
    """The register for one section/day (or lesson): roster, current marks, version and what the caller may do."""

    permission_map = {"get": "attendance.record.view"}

    def get(self, request):
        q = RegisterQuery(data=request.query_params)
        q.is_valid(raise_exception=True)
        d = q.validated_data
        section = self.section(d["section_id"])
        offering = None
        if d.get("offering_id"):
            offering = SubjectOffering.objects.filter(id=d["offering_id"], section=section).first()
            if offering is None:
                raise NotFoundError()
        if not self.can("attendance.record.view", section, offering):
            raise NotFoundError()
        data = services.register(section, d["date"], offering, d["period"])
        can_mark = self.can("attendance.record.create", section, offering)
        can_correct = self.can("attendance.record.update", section, offering)
        open_window = services.within_edit_window(d["date"], section.campus_id)
        return Response(
            {
                **data,
                "section": {"id": str(section.id), "name": section.name, "academic_year": section.academic_year.label},
                "offering_id": str(offering.id) if offering else None,
                "date": d["date"],
                "period": d["period"],
                "mode": config.get("attendance.mode", campus_id=section.campus_id),
                "can_mark": can_mark and d["date"] <= timezone.localdate() and (open_window or can_correct),
                "needs_reason": not open_window,
            }
        )


class MarkIn(serializers.Serializer):
    student_id = serializers.UUIDField()
    status = serializers.ChoiceField(sorted(services.STATUSES))
    note = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class OpIn(serializers.Serializer):
    op_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    offering_id = serializers.UUIDField(required=False, allow_null=True)
    date = serializers.DateField()
    period = serializers.IntegerField(required=False, min_value=0, max_value=20, default=0)
    marks = MarkIn(many=True, max_length=500)
    base_version = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    force = serializers.BooleanField(required=False, default=False)
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    client_time = serializers.DateTimeField(required=False)


class SyncIn(serializers.Serializer):
    ops = OpIn(many=True, max_length=100, allow_empty=False)


class SyncView(_Attendance):
    """Apply a batch of register ops (web saves send one; the mobile app flushes its offline queue)."""

    permission_map = {"post": "attendance.record.create"}

    def post(self, request):
        if not self.authz.has_any_allow("attendance.record.create"):
            raise PermissionDeniedError()  # per-register checks follow for everyone else
        s = SyncIn(data=request.data)
        s.is_valid(raise_exception=True)
        results = [
            services.apply_op(
                op,
                can_mark=lambda sec, off: self.can("attendance.record.create", sec, off),
                can_correct=lambda sec, off: self.can("attendance.record.update", sec, off),
            )
            for op in s.validated_data["ops"]
        ]
        return Response({"results": results})


class MyClassesView(_Attendance):
    """Registers the caller can take on a day, and whether each is done (the teacher's "today" list)."""

    permission_map = {"get": "attendance.record.create"}

    def get(self, request):
        if not self.authz.has_any_allow("attendance.record.create"):
            raise PermissionDeniedError()
        day = serializers.DateField().run_validation(
            request.query_params.get("date") or timezone.localdate().isoformat()
        )
        years = AcademicYear.objects.filter(start_date__lte=day, end_date__gte=day).values_list("id", flat=True)
        base = Section.objects.filter(academic_year_id__in=years).select_related(*SECTION_SELECT).order_by("name")
        if campus := request.headers.get("X-Campus-Id"):
            try:
                base = base.filter(campus_id=campus)
            except Exception:  # noqa: BLE001
                base = base.none()
        rows = []
        daily_sections = visible_sections(self.authz, "attendance.record.create", base) or base.none()
        taken = {
            (s, o, p): v
            for s, o, p, v in AttendanceSession.objects.filter(date=day).values_list(
                "section_id", "offering_id", "period", "version"
            )
        }
        for sec in daily_sections:
            if config.get("attendance.mode", campus_id=sec.campus_id) == "daily" and self.can(
                "attendance.record.create", sec
            ):
                rows.append(
                    {
                        "section_id": str(sec.id),
                        "section": sec.name,
                        "offering_id": None,
                        "subject": None,
                        "taken": (sec.id, None, 0) in taken,
                        "student_count": services.roster(sec, day).count(),
                    }
                )
        offerings = (
            SubjectOffering.objects.filter(section__in=base)
            .filter(self._offering_filter("attendance.record.create"))
            .select_related("section__program_level__program__org_unit", "subject")
            .order_by("section__name", "subject__name")
        )
        for off in offerings:
            if config.get("attendance.mode", campus_id=off.section.campus_id) == "period":
                rows.append(
                    {
                        "section_id": str(off.section_id),
                        "section": off.section.name,
                        "offering_id": str(off.id),
                        "subject": off.subject.name,
                        "taken": (off.section_id, off.id, 0) in taken,
                        "student_count": services.roster(off.section, day).count(),
                    }
                )
        return Response({"date": day, "data": rows})


def _range(request, section=None):
    start = request.query_params.get("from")
    end = request.query_params.get("to")
    if section is not None:
        ys, ye = services.year_bounds(section)
    else:
        ys, ye = timezone.localdate().replace(month=1, day=1), timezone.localdate()
    start = serializers.DateField().run_validation(start) if start else ys
    end = serializers.DateField().run_validation(end) if end else ye
    return start, end


class SectionSummaryView(_Attendance):
    permission_map = {"get": "attendance.record.view"}

    def get(self, request, pk):
        section = self.section(pk)
        if not self.can("attendance.record.view", section):
            raise PermissionDeniedError()
        start, end = _range(request, section)
        late = config.get("attendance.late_counts_as_present", campus_id=section.campus_id)
        threshold = config.get("attendance.threshold_percent", campus_id=section.campus_id)
        enrolled = list(services.roster(section, end))
        totals = services.student_totals([e.student_id for e in enrolled], start=start, end=end, late_counts=late)
        sessions = AttendanceSession.objects.filter(
            section=section, date__gte=start, date__lte=end, offering__isnull=True
        ).count()
        empty = {"present": 0, "absent": 0, "late": 0, "excused": 0, "sessions": 0, "percentage": None}
        return Response(
            {
                "section": {"id": str(section.id), "name": section.name},
                "from": start,
                "to": end,
                "threshold": threshold,
                "registers_taken": sessions,
                "data": [
                    {
                        "student_id": str(e.student_id),
                        "name": e.student.person_profile.display_name,
                        "roll_no": e.roll_no,
                        **totals.get(e.student_id, empty),
                    }
                    for e in enrolled
                ],
            }
        )


class StudentSummaryView(_Attendance):
    """A student's year so far: totals, monthly percentages and recent absences (guardians and students too)."""

    permission_map = {"get": "attendance.record.view"}

    def get(self, request, pk):
        student = (
            Student.objects.select_related(
                "person_profile", "current_enrollment__section__program_level__program__org_unit"
            )
            .filter(id=pk)
            .first()
        )
        if student is None or not student_scoping.can_see_student(self.authz, "attendance.record.view", student):
            raise NotFoundError()
        section = student.current_enrollment.section if student.current_enrollment else None
        campus = section.campus_id if section else student.home_campus_id
        start, end = _range(request, section)
        late = config.get("attendance.late_counts_as_present", campus_id=campus)
        totals = services.student_totals([student.id], start=start, end=end, late_counts=late).get(student.id)
        marks = AttendanceMark.objects.filter(
            student=student, session__date__gte=start, session__date__lte=end
        ).select_related("session__offering__subject")
        monthly: dict[str, dict[str, int]] = {}
        for m in marks:
            key = m.session.date.strftime("%Y-%m")
            b = monthly.setdefault(key, {"attended": 0, "counted": 0})
            if m.status != "excused":
                b["counted"] += 1
            if m.status == "present" or (late and m.status == "late"):
                b["attended"] += 1
        recent = [
            {
                "date": m.session.date,
                "status": m.status,
                "note": m.note,
                "subject": m.session.offering.subject.name if m.session.offering else None,
            }
            for m in sorted(marks, key=lambda m: m.session.date, reverse=True)
            if m.status != "present"
        ][:20]
        return Response(
            {
                "student": {"id": str(student.id), "name": student.person_profile.display_name},
                "from": start,
                "to": end,
                "threshold": config.get("attendance.threshold_percent", campus_id=campus),
                "totals": totals
                or {"present": 0, "absent": 0, "late": 0, "excused": 0, "sessions": 0, "percentage": None},
                "monthly": [
                    {"month": k, "percentage": services.percentage(v["attended"], v["counted"])}
                    for k, v in sorted(monthly.items())
                ],
                "recent": recent,
            }
        )
