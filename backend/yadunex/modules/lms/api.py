from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from yadunex.modules.academics.models import AcademicYear, SubjectOffering
from yadunex.modules.academics.scoping import OFFERING_FIELDS, offering_of
from yadunex.modules.students.models import Enrollment
from yadunex.modules.students.scoping import my_students
from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.api import TenantAPIView
from yadunex.platform_core.common.errors import NotFoundError, PermissionDeniedError
from yadunex.platform_core.files.api import file_payload
from yadunex.platform_core.rbac.authorizer import ALL, NONE

from .models import LmsItem, LmsProgress

OFFERING_SELECT = ("section__program_level__program__org_unit", "subject", "section__academic_year")


def family_sections(membership_id) -> dict:
    """{section_id: [student, …]} for the students this member acts for (self or linked children)."""
    out: dict = {}
    for s in my_students(membership_id).select_related("current_enrollment"):
        if s.current_enrollment_id and s.current_enrollment.status == "active":
            out.setdefault(s.current_enrollment.section_id, []).append(s)
    return out


def access(authz, ctx, offering) -> str | None:
    """'edit' (teacher), 'staff' (view all + progress), 'learner' (student), 'family' (guardian) or None."""
    target = offering_of(offering)
    if authz.allows("lms.content.create", target=target):
        return "edit"
    if authz.allows("lms.content.view", target=target):
        return "staff"
    students = family_sections(ctx.membership_id).get(offering.section_id, [])
    if any(str(s.membership_id) == str(ctx.membership_id) for s in students):
        return "learner"
    return "family" if students else None


def item_payload(i: LmsItem, done=None) -> dict:
    return {
        "id": str(i.id),
        "title": i.title,
        "kind": i.kind,
        "body": i.body,
        "url": i.url,
        "file": file_payload(i.file) if i.file_id else None,
        "position": i.position,
        "published": i.published,
        "completed": done,
    }


class _Lms(TenantAPIView):
    module_code = "lms"

    def offering(self, pk):
        o = SubjectOffering.objects.select_related(*OFFERING_SELECT).filter(id=pk).first()
        mode = access(self.authz, self.ctx, o) if o else None
        if mode is None:
            raise NotFoundError()
        return o, mode


class CoursesView(_Lms):
    """My courses: offerings I teach or oversee in the current year, or my (children's) section subjects."""

    def get(self, request):
        today = timezone.localdate()
        years = AcademicYear.objects.filter(start_date__lte=today, end_date__gte=today).values_list("id", flat=True)
        base = SubjectOffering.objects.filter(section__academic_year_id__in=years).select_related(*OFFERING_SELECT)
        family = family_sections(self.ctx.membership_id)
        grants = [self.authz.query_filter(code, OFFERING_FIELDS) for code in ("lms.content.view", "lms.content.create")]
        if ALL in grants:
            qs = base  # institute-wide staff see every course
        else:
            # NB: build from a real condition; Q() | x collapses to x and would drop the staff part.
            q = Q(section_id__in=list(family.keys()))
            for g in grants:
                if g != NONE:
                    q |= g
            qs = base.filter(q)
        qs = qs.distinct().order_by("section__name", "subject__name")[:300]
        published = dict(
            LmsItem.objects.filter(offering__in=qs, published=True)
            .values("offering_id")
            .annotate(n=Count("id"))
            .values_list("offering_id", "n")
        )
        mine = [s.id for ss in family.values() for s in ss if str(s.membership_id) == str(self.ctx.membership_id)]
        done = (
            dict(
                LmsProgress.objects.filter(student_id__in=mine, item__offering__in=qs)
                .values("item__offering_id")
                .annotate(n=Count("id"))
                .values_list("item__offering_id", "n")
            )
            if mine
            else {}
        )
        return Response(
            {
                "data": [
                    {
                        "offering_id": str(o.id),
                        "subject": o.subject.name,
                        "section": o.section.name,
                        "items": published.get(o.id, 0),
                        "completed": done.get(o.id) if mine else None,
                        "mode": access(self.authz, self.ctx, o),
                    }
                    for o in qs
                ]
            }
        )


class ItemIn(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    kind = serializers.ChoiceField(LmsItem.Kind.values)
    body = serializers.CharField(max_length=20000, required=False, allow_blank=True, default="")
    url = serializers.URLField(max_length=500, required=False, allow_blank=True, default="")
    file_id = serializers.UUIDField(required=False, allow_null=True)
    published = serializers.BooleanField(default=False)

    def validate(self, d):
        if d["kind"] == "link" and not d["url"].lower().startswith(("https://", "http://")):
            raise serializers.ValidationError({"url": ["Give an http(s) link."]})
        if d["kind"] == "file" and not d.get("file_id"):
            raise serializers.ValidationError({"file_id": ["Upload a file."]})
        if d["kind"] == "text" and not d["body"].strip():
            raise serializers.ValidationError({"body": ["Write the content."]})
        return d


class ItemsView(_Lms):
    def get(self, request, pk):
        o, mode = self.offering(pk)
        items = LmsItem.objects.filter(offering=o).select_related("file").order_by("position", "created_at")
        if mode not in ("edit", "staff"):
            items = items.filter(published=True)
        students = family_sections(self.ctx.membership_id).get(o.section_id, [])
        me = next((s for s in students if str(s.membership_id) == str(self.ctx.membership_id)), None)
        done = (
            set(LmsProgress.objects.filter(student=me, item__offering=o).values_list("item_id", flat=True))
            if me
            else set()
        )
        return Response(
            {
                "offering": {"id": str(o.id), "subject": o.subject.name, "section": o.section.name},
                "mode": mode,
                "data": [item_payload(i, (i.id in done) if me else None) for i in items],
            }
        )

    @transaction.atomic
    def post(self, request, pk):
        from yadunex.platform_core.files import services as files

        o, mode = self.offering(pk)
        if mode != "edit":
            raise PermissionDeniedError()
        s = ItemIn(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        last = LmsItem.objects.filter(offering=o).order_by("-position").values_list("position", flat=True).first() or 0
        item = LmsItem.objects.create(
            offering=o,
            title=d["title"].strip(),
            kind=d["kind"],
            body=d["body"],
            url=d["url"],
            published=d["published"],
            position=last + 1,
            created_by_id=self.ctx.membership_id,
        )
        if d["kind"] == "file":
            item.file = files.claim(d["file_id"], owner_type="lms.item", owner_id=item.id, purpose="lms")
            item.save(update_fields=["file", "updated_at"])
        audit.record("lms.item.create", "lms.item", item.id, changes={"title": item.title, "offering": str(o.id)})
        return Response(item_payload(item), status=201)


class ItemUpdateIn(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False)
    body = serializers.CharField(max_length=20000, required=False, allow_blank=True)
    published = serializers.BooleanField(required=False)
    position = serializers.IntegerField(required=False, min_value=0)


class ItemView(_Lms):
    def _item(self, pk):
        i = LmsItem.objects.select_related("file").filter(id=pk).first()
        if i is None:
            raise NotFoundError()
        o, mode = self.offering(i.offering_id)
        if mode not in ("edit", "staff") and not i.published:
            raise NotFoundError()
        return i, mode

    def patch(self, request, pk):
        i, mode = self._item(pk)
        if mode != "edit":
            raise PermissionDeniedError()
        s = ItemUpdateIn(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        for k, v in s.validated_data.items():
            setattr(i, k, v)
        i.save()
        audit.record("lms.item.update", "lms.item", i.id, changes={k: str(v) for k, v in s.validated_data.items()})
        return Response(item_payload(i))


class CompleteView(_Lms):
    """A student marks content done (only for themselves)."""

    def post(self, request, pk):
        i = LmsItem.objects.filter(id=pk, published=True).first()
        if i is None:
            raise NotFoundError()
        students = family_sections(self.ctx.membership_id).get(
            SubjectOffering.objects.filter(id=i.offering_id).values_list("section_id", flat=True).first(), []
        )
        me = next((s for s in students if str(s.membership_id) == str(self.ctx.membership_id)), None)
        if me is None:
            raise PermissionDeniedError("Only the student can mark their own progress")
        LmsProgress.objects.get_or_create(item=i, student=me, defaults={"completed_at": timezone.now()})
        return Response({"completed": True})


class ProgressView(_Lms):
    """Who has completed what in an offering (teachers and academic staff)."""

    def get(self, request, pk):
        o, mode = self.offering(pk)
        if mode not in ("edit", "staff"):
            raise PermissionDeniedError()
        items = list(LmsItem.objects.filter(offering=o, published=True).order_by("position"))
        enrolled = (
            Enrollment.objects.filter(section_id=o.section_id, status="active")
            .select_related("student__person_profile")
            .order_by("roll_no")
        )
        done: dict = {}
        for sid, iid in LmsProgress.objects.filter(item__in=items).values_list("student_id", "item_id"):
            done.setdefault(sid, set()).add(iid)
        return Response(
            {
                "items": [{"id": str(i.id), "title": i.title} for i in items],
                "data": [
                    {
                        "student_id": str(e.student_id),
                        "name": e.student.person_profile.display_name,
                        "completed": [str(i.id) for i in items if i.id in done.get(e.student_id, set())],
                    }
                    for e in enrolled
                ],
            }
        )


def can_read_file(authz, ctx, f) -> bool:
    i = LmsItem.objects.filter(id=f.owner_id).first()
    if i is None:
        return False
    o = SubjectOffering.objects.select_related(*OFFERING_SELECT).get(id=i.offering_id)
    mode = access(authz, ctx, o)
    return mode in ("edit", "staff") or (mode is not None and i.published)
