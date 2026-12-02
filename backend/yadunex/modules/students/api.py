from django.db.models import Q
from rest_framework import mixins, serializers
from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView, TenantViewSet
from yadunex.platform_core.common.errors import NotFoundError, PermissionDeniedError
from yadunex.platform_core.rbac.scopes import ScopeTarget

from . import scoping, services
from .models import Guardian, GuardianLink, Student, StudentTransfer

SELECT = (
    "person_profile",
    "current_enrollment__section__program_level__program__org_unit",
    "current_enrollment__academic_year",
)


def _student(view, pk) -> Student:
    s = Student.objects.select_related(*SELECT).filter(id=pk).first()
    if s is None or not scoping.can_see_student(view.authz, "students.student.view", s):
        raise NotFoundError()
    return s


def _profile(p, *, sensitive: bool) -> dict:
    out = {
        "first_name": p.first_name,
        "last_name": p.last_name,
        "display_name": p.display_name,
        "email": p.email,
        "phone": p.phone,
    }
    if sensitive:
        out.update({"date_of_birth": p.date_of_birth, "gender": p.custom_fields.get("gender", "")})
    return out


def student_payload(view, s: Student, *, detail: bool = False) -> dict:
    target = scoping.student_target(s)
    sensitive = view.authz.allows("students.sensitive_profile.view", target=target)
    e = s.current_enrollment
    out = {
        "id": str(s.id),
        "admission_no": s.admission_no,
        "status": s.status,
        "home_campus_id": str(s.home_campus_id),
        "admission_date": s.admission_date,
        "has_login": s.membership_id is not None,
        "profile": _profile(s.person_profile, sensitive=sensitive),
        "current": {
            "enrollment_id": str(e.id),
            "section_id": str(e.section_id),
            "section": e.section.name,
            "academic_year": e.academic_year.label,
            "roll_no": e.roll_no,
        }
        if e
        else None,
    }
    if detail:
        out["custom_fields"] = s.custom_fields
        out["guardians"] = (
            [
                {
                    "link_id": str(link.id),
                    "guardian_id": str(link.guardian_id),
                    "relationship": link.relationship,
                    "is_primary": link.is_primary,
                    "can_pay_fees": link.can_pay_fees,
                    "can_view_results": link.can_view_results,
                    "can_pickup": link.can_pickup,
                    "receives_notifications": link.receives_notifications,
                    "has_login": link.guardian.membership_id is not None,
                    "profile": _profile(link.guardian.person_profile, sensitive=False),
                    "children": link.guardian.links.count(),
                }
                for link in s.guardian_links.select_related("guardian__person_profile").order_by("-is_primary")
            ]
            if view.authz.allows("students.guardian.view", target=target)
            else []
        )
        out["enrollments"] = [
            {
                "id": str(x.id),
                "section": x.section.name,
                "academic_year": x.academic_year.label,
                "roll_no": x.roll_no,
                "status": x.status,
                "start_date": x.start_date,
                "end_date": x.end_date,
            }
            for x in s.enrollments.select_related("section", "academic_year").order_by("-start_date", "-created_at")
        ]
        out["status_reason"] = s.status_reason
    return out


class GuardianInput(serializers.Serializer):
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    relationship = serializers.ChoiceField(GuardianLink.Relationship.choices, default="other")
    is_primary = serializers.BooleanField(default=False)
    occupation = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")


class StudentCreate(serializers.Serializer):
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    campus_id = serializers.UUIDField()
    section_id = serializers.UUIDField(required=False, allow_null=True)
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    gender = serializers.CharField(max_length=16, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    admission_date = serializers.DateField(required=False, allow_null=True)
    custom_fields = serializers.DictField(required=False, default=dict)
    guardians = GuardianInput(many=True, required=False, default=list)


class StudentUpdate(serializers.Serializer):
    first_name = serializers.CharField(max_length=100, required=False)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    custom_fields = serializers.DictField(required=False)


#: Public sort keys → ORM fields (whitelist: clients never order by arbitrary columns).
ORDERING = {
    "name": "person_profile__first_name",
    "admission_no": "admission_no",
    "admission_date": "admission_date",
    "section": "current_enrollment__section__name",
    "status": "status",
}


class StudentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "students"
    permission_map = {
        "list": "students.student.view",
        "retrieve": "students.student.view",
        "create": "students.student.create",
        "partial_update": "students.student.update",
    }

    def get_queryset(self):
        qs = Student.objects.select_related(*SELECT).order_by("person_profile__first_name", "admission_no")
        qp = self.request.query_params
        if v := qp.get("section_id"):
            qs = qs.filter(current_enrollment__section_id=v)
        if v := qp.get("status"):
            qs = qs.filter(status=v)
        elif qp.get("include_inactive") != "1":
            qs = qs.exclude(status__in=Student.INACTIVE)
        if q := qp.get("q", "").strip():
            qs = qs.filter(
                Q(person_profile__first_name__icontains=q)
                | Q(person_profile__last_name__icontains=q)
                | Q(admission_no__icontains=q)
            )
        visible = scoping.visible_students(self.authz, "students.student.view", qs)
        if visible is None:
            raise PermissionDeniedError()
        if campus := self.request.headers.get("X-Campus-Id"):
            try:
                visible = visible.filter(home_campus_id=campus)
            except Exception:  # noqa: BLE001
                visible = visible.none()
        if (order := qp.get("ordering", "")) and order.lstrip("-") in ORDERING:
            field = ORDERING[order.lstrip("-")]
            visible = visible.order_by(f"-{field}" if order.startswith("-") else field, "id")
        return visible

    def list(self, request):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response([student_payload(self, s) for s in page])

    def retrieve(self, request, pk=None):
        return Response(student_payload(self, _student(self, pk), detail=True))

    def create(self, request):
        s = StudentCreate(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        target = ScopeTarget.of_campus(d["campus_id"])
        if d.get("section_id"):
            from yadunex.modules.academics.models import Section
            from yadunex.modules.academics.scoping import section_of

            section = (
                Section.objects.select_related("program_level__program__org_unit").filter(id=d["section_id"]).first()
            )
            if section is None:
                raise serializers.ValidationError({"section_id": ["Not found."]})
            target = section_of(section)
        self.require_target("students.student.create", target)
        student = services.create_student(**d)
        return Response(student_payload(self, _student(self, student.id), detail=True), status=201)

    def partial_update(self, request, pk=None):
        from yadunex.platform_core.audit import services as audit

        student = _student(self, pk)
        self.require_target("students.student.update", scoping.student_target(student))
        s = StudentUpdate(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        if "date_of_birth" in d:
            # Whoever may not see the date of birth may not overwrite it either.
            self.require_target("students.sensitive_profile.view", scoping.student_target(student))
        p = student.person_profile
        before = {f: getattr(p, f) for f in ("first_name", "last_name", "email", "phone", "date_of_birth")}
        for f in before:
            if f in d:
                setattr(p, f, d[f])
        p.save()
        if "custom_fields" in d:
            student.custom_fields = services._validate_custom_fields(d["custom_fields"])
            student.save(update_fields=["custom_fields", "updated_at"])
        audit.record(
            "students.update",
            "students.student",
            student.id,
            campus_id=student.home_campus_id,
            changes=audit.diff({k: str(v) for k, v in before.items()}, {f: str(getattr(p, f)) for f in before}),
        )
        return Response(student_payload(self, _student(self, pk), detail=True))


class StudentCommandView(TenantAPIView):
    module_code = "students"
    permission_map = {"post": "students.student.update"}

    def post(self, request, pk, command):
        student = _student(self, pk)
        target = scoping.student_target(student)
        if command == "withdraw":
            self.require_target("students.student.delete", target)
            services.withdraw(student, reason=str(request.data.get("reason", "")))
        elif command == "enroll":
            from yadunex.modules.academics.models import Section
            from yadunex.modules.academics.scoping import section_of

            self.require_target("students.student.update", target)
            section_id = serializers.UUIDField().run_validation(request.data.get("section_id"))
            dest = Section.objects.select_related("program_level__program__org_unit").filter(id=section_id).first()
            if dest is None:
                raise serializers.ValidationError({"section_id": ["Not found."]})
            self.require_target("students.student.update", section_of(dest))  # must also cover the destination
            services.enroll(student, section_id=dest.id, roll_no=request.data.get("roll_no"))
        else:  # invite-login
            self.require_target("students.student.assign", target)
            _, raw = services.invite_login(
                student, kind="student", invited_by=self.ctx.user_id, email=request.data.get("email")
            )
            _send_invite(self, student.person_profile.email or request.data.get("email"), raw)
        return Response(student_payload(self, _student(self, pk), detail=True))


def _send_invite(view, email, raw):
    from yadunex.platform_core.tenancy.services import send_invite

    send_invite(view.ctx.tenant_id, email, raw)


class StudentGuardiansView(TenantAPIView):
    module_code = "students"
    permission_map = {"post": "students.guardian.update"}

    def post(self, request, pk):
        student = _student(self, pk)
        self.require_target("students.guardian.update", scoping.student_target(student))
        s = GuardianInput(data=request.data)
        s.is_valid(raise_exception=True)
        services.add_guardian(student, **s.validated_data)
        return Response(student_payload(self, _student(self, pk), detail=True), status=201)


class LinkUpdate(serializers.Serializer):
    relationship = serializers.ChoiceField(GuardianLink.Relationship.choices, required=False)
    is_primary = serializers.BooleanField(required=False)
    can_pay_fees = serializers.BooleanField(required=False)
    can_view_results = serializers.BooleanField(required=False)
    can_pickup = serializers.BooleanField(required=False)
    receives_notifications = serializers.BooleanField(required=False)


class GuardianLinkView(TenantAPIView):
    module_code = "students"
    permission_map = {"patch": "students.guardian.update", "post": "students.guardian.update"}

    def _link(self, pk) -> GuardianLink:
        link = GuardianLink.objects.select_related(*(f"student__{x}" for x in SELECT)).filter(id=pk).first()
        if link is None or not scoping.can_see_student(self.authz, "students.student.view", link.student):
            raise NotFoundError()
        self.require_target("students.guardian.update", scoping.student_target(link.student))
        return link

    def patch(self, request, pk):
        link = self._link(pk)
        s = LinkUpdate(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        services.update_link(link, **s.validated_data)
        return Response(student_payload(self, _student(self, link.student_id), detail=True))

    def post(self, request, pk):  # :remove
        link = self._link(pk)
        student_id = link.student_id
        services.remove_link(link)
        return Response(student_payload(self, _student(self, student_id), detail=True))


class GuardianViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "students"
    permission_map = {"list": "students.guardian.view", "retrieve": "students.guardian.view"}

    def get_queryset(self):
        qs = Guardian.objects.select_related("person_profile").order_by("person_profile__first_name")
        if q := self.request.query_params.get("q", "").strip():
            qs = qs.filter(Q(person_profile__first_name__icontains=q) | Q(person_profile__email__icontains=q))
        visible = scoping.visible_guardians(self.authz, "students.guardian.view", self.ctx.membership_id, qs)
        if visible is None:
            raise PermissionDeniedError()
        return visible

    def _payload(self, g: Guardian) -> dict:
        return {
            "id": str(g.id),
            "profile": _profile(g.person_profile, sensitive=False),
            "occupation": g.occupation,
            "has_login": g.membership_id is not None,
            "children": [
                {"student_id": str(link.student_id), "relationship": link.relationship}
                for link in g.links.all()
                if scoping.can_see_student(self.authz, "students.student.view", link.student)
            ],
        }

    def list(self, request):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response([self._payload(g) for g in page])

    def retrieve(self, request, pk=None):
        g = self.get_queryset().filter(id=pk).first()
        if g is None:
            raise NotFoundError()
        return Response(self._payload(g))


class GuardianInviteView(TenantAPIView):
    module_code = "students"
    permission_map = {"post": "students.student.assign"}

    def post(self, request, pk):
        g = Guardian.objects.select_related("person_profile").filter(id=pk).first()
        if g is None or not scoping.can_see_guardian(self.authz, "students.guardian.view", self.ctx.membership_id, g):
            raise NotFoundError()
        # Whoever may give a login to ANY of the guardian's children may invite the guardian.
        if not any(
            self.authz.allows("students.student.assign", target=scoping.student_target(link.student))
            for link in g.links.select_related(*(f"student__{x}" for x in SELECT))
        ):
            raise PermissionDeniedError()
        _, raw = services.invite_login(g, kind="guardian", invited_by=self.ctx.user_id, email=request.data.get("email"))
        _send_invite(self, g.person_profile.email, raw)
        return Response({"id": str(g.id), "has_login": True})


class TransferSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.person_profile.display_name", read_only=True)
    from_section = serializers.CharField(source="from_enrollment.section.name", read_only=True)
    to_section_name = serializers.CharField(source="to_section.name", read_only=True)

    class Meta:
        model = StudentTransfer
        fields = [
            "id",
            "student_id",
            "student_name",
            "from_section",
            "to_section_id",
            "to_section_name",
            "status",
            "reason",
            "decision_note",
            "created_at",
            "decided_at",
        ]


class TransferViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "students"
    serializer_class = TransferSerializer
    permission_map = {
        "list": "students.transfer.create",
        "retrieve": "students.transfer.create",
        "create": "students.transfer.create",
    }

    def get_queryset(self):
        qs = StudentTransfer.objects.select_related(
            "student__person_profile", "from_enrollment__section", "to_section"
        ).order_by("-created_at")
        if v := self.request.query_params.get("status"):
            qs = qs.filter(status=v)
        visible = scoping.visible_students(self.authz, "students.transfer.create", Student.objects.all())
        if visible is None:
            visible = scoping.visible_students(self.authz, "students.transfer.approve", Student.objects.all())
        if visible is None:
            raise PermissionDeniedError()
        return qs.filter(student__in=visible)

    def create(self, request):
        student = _student(self, request.data.get("student_id"))
        self.require_target("students.transfer.create", scoping.student_target(student))
        to_section_id = serializers.UUIDField().run_validation(request.data.get("to_section_id"))
        from yadunex.modules.academics.models import Section
        from yadunex.modules.academics.scoping import section_of

        dest = Section.objects.select_related("program_level__program__org_unit").filter(id=to_section_id).first()
        if dest is None:
            raise serializers.ValidationError({"to_section_id": ["Not found."]})
        self.require_target("students.transfer.create", section_of(dest))  # must also cover the destination
        t = services.request_transfer(
            student,
            to_section_id=to_section_id,
            reason=str(request.data.get("reason", "")),
            requested_by=self.ctx.user_id,
        )
        return Response(TransferSerializer(t).data, status=201)


class TransferDecisionView(TenantAPIView):
    module_code = "students"
    permission_map = {"post": "students.transfer.approve"}

    def post(self, request, pk, decision):
        from yadunex.modules.academics.scoping import section_of

        t = (
            StudentTransfer.objects.select_related("student", "to_section__program_level__program__org_unit")
            .filter(id=pk)
            .first()
        )
        if t is None:
            raise NotFoundError()
        student = _student(self, t.student_id)
        self.require_target("students.transfer.approve", scoping.student_target(student))
        self.require_target("students.transfer.approve", section_of(t.to_section))
        if t.requested_by_id == self.ctx.user_id and decision == "approve":
            raise PermissionDeniedError("You cannot approve a transfer you requested")  # separation of duties
        t = services.decide_transfer(
            t, approve=decision == "approve", decided_by=self.ctx.user_id, note=str(request.data.get("note", ""))
        )
        return Response(TransferSerializer(t).data)


class PromotionView(TenantAPIView):
    module_code = "students"
    permission_map = {"post": "students.promotion.publish"}

    def post(self, request):
        from yadunex.modules.academics.models import Section
        from yadunex.modules.academics.scoping import section_of

        graduate = bool(request.data.get("graduate"))
        for key in ("from_section_id",) if graduate else ("from_section_id", "to_section_id"):
            section = (
                Section.objects.select_related("program_level__program__org_unit")
                .filter(id=request.data.get(key))
                .first()
            )
            if section is None:
                raise serializers.ValidationError({key: ["Not found."]})
            self.require_target("students.promotion.publish", section_of(section))
        return Response(
            services.promote(
                from_section_id=request.data["from_section_id"],
                to_section_id=request.data.get("to_section_id"),
                detain_student_ids=request.data.get("detain_student_ids") or [],
                graduate=graduate,
            )
        )


class ImportView(TenantAPIView):
    """CSV-shaped rows (parsed by the client) → validation preview, or all-or-nothing commit."""

    module_code = "students"
    permission_map = {"post": "students.student.import"}

    def post(self, request, mode):
        rows = request.data.get("rows")
        if not isinstance(rows, list) or not rows:
            raise serializers.ValidationError({"rows": ["Provide at least one row."]})
        from yadunex.platform_core.tenancy.models import Campus

        codes = {str(r.get("campus_code", "")).strip().lower() for r in rows if isinstance(r, dict)}
        for campus in Campus.objects.all():
            if campus.code.lower() in codes:
                self.require("students.student.import", campus.id)
        if not codes:
            self.require("students.student.import")
        return Response(services.import_students([r for r in rows if isinstance(r, dict)], commit=mode == "commit"))


class MyStudentsView(TenantAPIView):
    """Students and guardians see their own records here (driven entirely by `self` / `linked` scopes)."""

    module_code = "students"
    permission_map = {"get": "students.student.view"}

    def get(self, request):
        mine = (
            Student.objects.select_related(*SELECT)
            .filter(
                Q(membership_id=self.ctx.membership_id)
                | Q(guardian_links__guardian__membership_id=self.ctx.membership_id)
            )
            .distinct()
        )
        return Response(
            {
                "data": [
                    student_payload(self, s, detail=True)
                    for s in mine
                    if scoping.can_see_student(self.authz, "students.student.view", s)
                ]
            }
        )


class StudentStatsView(TenantAPIView):
    """Dashboard figures over the students the caller may see (same scope rules as the list)."""

    module_code = "students"
    permission_map = {"get": "students.student.view"}

    def get(self, request):
        from datetime import timedelta

        from django.db.models import Count
        from django.db.models.functions import TruncMonth
        from django.utils import timezone

        visible = scoping.visible_students(self.authz, "students.student.view", Student.objects.all())
        if visible is None:
            raise PermissionDeniedError()
        if campus := request.headers.get("X-Campus-Id"):
            try:
                visible = visible.filter(home_campus_id=campus)
            except Exception:  # noqa: BLE001
                visible = visible.none()
        active = visible.exclude(status__in=Student.INACTIVE)
        by_level = (
            active.filter(current_enrollment__isnull=False)
            .values(
                "current_enrollment__section__program_level__name",
                "current_enrollment__section__program_level__sequence",
            )
            .annotate(n=Count("id"))
            .order_by(
                "current_enrollment__section__program_level__sequence",
                "current_enrollment__section__program_level__name",
            )
        )
        since = (timezone.localdate().replace(day=1) - timedelta(days=150)).replace(day=1)
        monthly = (
            visible.filter(admission_date__gte=since)
            .annotate(m=TruncMonth("admission_date"))
            .values("m")
            .annotate(n=Count("id"))
            .order_by("m")
        )
        return Response(
            {
                "active": active.count(),
                "unplaced": active.filter(current_enrollment__isnull=True).count(),
                "by_status": {r["status"]: r["n"] for r in visible.values("status").annotate(n=Count("id")).order_by()},
                "by_level": [
                    {"label": r["current_enrollment__section__program_level__name"], "value": r["n"]} for r in by_level
                ],
                "admissions_by_month": [{"month": r["m"].isoformat()[:7], "value": r["n"]} for r in monthly],
            }
        )
