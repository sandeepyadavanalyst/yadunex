from django.apps import apps
from django.db import transaction
from rest_framework import serializers
from rest_framework.response import Response

from yadunex.modules.audience import scope_label, scope_target
from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.api import TenantAPIView
from yadunex.platform_core.common.errors import NotFoundError, PermissionDeniedError, ValidationFailed
from yadunex.platform_core.files.api import file_payload
from yadunex.platform_core.rbac.scopes import ScopeTarget

from .models import Document


def _family_scopes(membership_id) -> set[tuple[str, str | None]]:
    """(scope_type, id) pairs a student or guardian belongs to through their (children's) enrollment."""
    if not apps.is_installed("yadunex.modules.students"):
        return set()
    from yadunex.modules.students.scoping import my_students

    out: set[tuple[str, str | None]] = set()
    for s in my_students(membership_id).select_related("current_enrollment"):
        out.add(("institute", None))
        out.add(("campus", str(s.home_campus_id)))
        if s.current_enrollment_id and s.current_enrollment.status == "active":
            out.add(("section", str(s.current_enrollment.section_id)))
    return out


def _staff_can_view(authz, ctx, d: Document) -> bool:
    """Staff reach: rights at the document's scope; plus anyone with view rights anywhere for institute-wide
    documents, and members based on that campus for campus documents (teachers' rights are section-level)."""
    target = scope_target(d.scope_type, d.scope_id) or ScopeTarget()
    if authz.allows("documents.document.view", target=target) or authz.allows(
        "documents.document.create", target=target
    ):
        return True
    if not authz.has_any_allow("documents.document.view"):
        return False
    if d.scope_type == Document.Scope.INSTITUTE:
        return True
    if d.scope_type == Document.Scope.CAMPUS:
        from yadunex.platform_core.tenancy.models import Membership

        return Membership.objects.filter(id=ctx.membership_id, primary_campus_id=d.scope_id).exists()
    return False


def can_view(authz, ctx, d: Document, family=None) -> bool:
    if d.archived:
        return False
    if _staff_can_view(authz, ctx, d):
        return True
    if d.audience != Document.Audience.EVERYONE:
        return False
    family = family if family is not None else _family_scopes(ctx.membership_id)
    return (d.scope_type, str(d.scope_id) if d.scope_id else None) in family


def can_read_file(authz, ctx, f) -> bool:
    d = Document.objects.filter(id=f.owner_id).first()
    return bool(d) and can_view(authz, ctx, d)


def payload(d: Document) -> dict:
    return {
        "id": str(d.id),
        "title": d.title,
        "description": d.description,
        "category": d.category,
        "scope_type": d.scope_type,
        "scope_id": str(d.scope_id) if d.scope_id else None,
        "scope_label": scope_label(d.scope_type, d.scope_id),
        "audience": d.audience,
        "file": file_payload(d.file),
        "published_by": getattr(getattr(d.published_by, "profile", None), "display_name", "")
        if d.published_by_id
        else "",
        "created_at": d.created_at,
    }


class DocumentIn(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    category = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    file_id = serializers.UUIDField()
    scope_type = serializers.ChoiceField(Document.Scope.values)
    scope_id = serializers.UUIDField(required=False, allow_null=True)
    audience = serializers.ChoiceField(Document.Audience.values, default=Document.Audience.STAFF)


class DocumentsView(TenantAPIView):
    module_code = "documents"

    def get(self, request):
        qs = (
            Document.objects.filter(archived=False)
            .select_related("file", "published_by__profile")
            .order_by("-created_at")
        )
        if c := request.query_params.get("category"):
            qs = qs.filter(category=c)
        if q := request.query_params.get("q", "").strip():
            qs = qs.filter(title__icontains=q)
        family = _family_scopes(self.ctx.membership_id)
        rows = [d for d in qs[:1000] if can_view(self.authz, self.ctx, d, family)]
        return Response(
            {"data": [payload(d) for d in rows[:300]], "categories": sorted({d.category for d in rows if d.category})}
        )

    @transaction.atomic
    def post(self, request):
        from yadunex.platform_core.files import services as files

        s = DocumentIn(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        if d["scope_type"] != "institute" and not d.get("scope_id"):
            raise ValidationFailed(
                errors=[{"field": "scope_id", "code": "required", "message": "Choose the campus or section"}]
            )
        target = scope_target(d["scope_type"], d.get("scope_id"))
        if target is None:
            raise ValidationFailed(errors=[{"field": "scope_id", "code": "not_found", "message": "Not found"}])
        if not self.authz.allows("documents.document.create", target=target):
            raise PermissionDeniedError()
        doc = Document(
            title=d["title"].strip(),
            description=d["description"],
            category=d["category"].strip()[:64],
            scope_type=d["scope_type"],
            scope_id=d.get("scope_id"),
            audience=d["audience"],
            published_by_id=self.ctx.membership_id,
        )
        doc.file_id = d["file_id"]  # validated by claim() below
        doc.save()
        files.claim(d["file_id"], owner_type="documents.document", owner_id=doc.id, purpose="document")
        audit.record(
            "documents.publish",
            "documents.document",
            doc.id,
            changes={"title": doc.title, "scope": doc.scope_type, "audience": doc.audience},
        )
        return Response(payload(Document.objects.select_related("file").get(id=doc.id)), status=201)


class DocumentArchiveView(TenantAPIView):
    module_code = "documents"

    def post(self, request, pk):
        d = Document.objects.filter(id=pk, archived=False).first()
        if d is None or not can_view(self.authz, self.ctx, d):
            raise NotFoundError()
        if not self.authz.allows(
            "documents.document.delete", target=scope_target(d.scope_type, d.scope_id) or ScopeTarget()
        ):
            raise PermissionDeniedError()
        d.archived = True
        d.save(update_fields=["archived", "updated_at"])
        audit.record("documents.archive", "documents.document", d.id, changes={"title": d.title})
        return Response(status=204)
