from django.db.models import Count, Q
from rest_framework import serializers
from rest_framework.response import Response

from yadunex.modules.audience import scope_label, scope_target
from yadunex.platform_core.common.api import TenantAPIView
from yadunex.platform_core.common.errors import NotFoundError, PermissionDeniedError, ValidationFailed
from yadunex.platform_core.rbac.scopes import ScopeTarget

from . import services
from .models import Announcement, AnnouncementRecipient


def payload(a: Announcement, *, report=False, read_at=None) -> dict:
    out = {
        "id": str(a.id),
        "title": a.title,
        "body": a.body,
        "scope_type": a.scope_type,
        "scope_id": str(a.scope_id) if a.scope_id else None,
        "scope_label": scope_label(a.scope_type, a.scope_id),
        "groups": a.groups,
        "channels": a.channels,
        "sent_at": a.sent_at,
        "sent_by": getattr(getattr(a.sent_by, "profile", None), "display_name", "") if a.sent_by_id else "",
        "attachment": {"id": str(a.attachment_id), "name": a.attachment.original_name} if a.attachment_id else None,
        "read_at": read_at,
    }
    if report:
        from yadunex.platform_core.notify.models import Delivery

        by_channel: dict = {}
        for row in (
            Delivery.objects.filter(source_type="comms.announcement", source_id=a.id)
            .values("channel", "status")
            .annotate(n=Count("id"))
        ):
            by_channel.setdefault(row["channel"], {})[row["status"]] = row["n"]
        reads = a.recipients.aggregate(total=Count("id"), read=Count("id", filter=Q(read_at__isnull=False)))
        out["report"] = {"recipients": a.recipient_count, "in_app": reads, "channels": by_channel}
    return out


class AudienceIn(serializers.Serializer):
    scope_type = serializers.ChoiceField(Announcement.Scope.values)
    scope_id = serializers.UUIDField(required=False, allow_null=True)
    groups = serializers.ListField(child=serializers.ChoiceField(services.GROUPS), allow_empty=False)
    channels = serializers.ListField(child=serializers.ChoiceField(services.EXTERNAL), required=False, default=list)


class SendIn(AudienceIn):
    title = serializers.CharField(max_length=200)
    body = serializers.CharField(max_length=5000)
    attachment_id = serializers.UUIDField(required=False, allow_null=True)


class _Comms(TenantAPIView):
    module_code = "comms"

    def check_audience(self, d) -> None:
        target = scope_target(d["scope_type"], d.get("scope_id"))
        if target is None:
            raise ValidationFailed(errors=[{"field": "scope_id", "code": "not_found", "message": "Audience not found"}])
        if not self.authz.allows("comms.announcement.create", target=target):
            raise PermissionDeniedError("You can't send to this audience")
        if d.get("channels") and not self.authz.allows("comms.external.create", target=target):
            raise PermissionDeniedError("You can send in-app only; email, SMS and push need extra permission")


class PreviewView(_Comms):
    def post(self, request):
        s = AudienceIn(data=request.data)
        s.is_valid(raise_exception=True)
        self.check_audience(s.validated_data)
        return Response(services.preview(**s.validated_data))


class AnnouncementsView(_Comms):
    """?view=inbox (default: what I received) | sent (what I, or people in my scope, sent)."""

    def get(self, request):
        view = request.query_params.get("view", "inbox")
        if view == "sent":
            qs = Announcement.objects.select_related("sent_by__profile", "attachment").order_by("-sent_at")
            visible = [
                a
                for a in qs[:500]
                if str(a.sent_by_id) == str(self.ctx.membership_id)
                or self.authz.allows(
                    "comms.announcement.view", target=scope_target(a.scope_type, a.scope_id) or ScopeTarget()
                )
            ]
            return Response({"data": [payload(a, report=True) for a in visible[:200]]})
        rows = (
            AnnouncementRecipient.objects.filter(membership_id=self.ctx.membership_id)
            .select_related("announcement__sent_by__profile", "announcement__attachment")
            .order_by("-announcement__sent_at")[:200]
        )
        return Response(
            {
                "data": [payload(r.announcement, read_at=r.read_at) for r in rows],
                "unread": AnnouncementRecipient.objects.filter(
                    membership_id=self.ctx.membership_id, read_at=None
                ).count(),
            }
        )

    def post(self, request):
        s = SendIn(data=request.data)
        s.is_valid(raise_exception=True)
        self.check_audience(s.validated_data)
        a = services.send(**s.validated_data)
        return Response(payload(a, report=True), status=201)


def _can_see(authz, ctx, a: Announcement) -> tuple[bool, bool]:
    """(may read, may see the delivery report)."""
    sender = str(a.sent_by_id) == str(ctx.membership_id)
    target = scope_target(a.scope_type, a.scope_id) or ScopeTarget()
    manager = sender or authz.allows("comms.announcement.view", target=target)
    recipient = AnnouncementRecipient.objects.filter(announcement=a, membership_id=ctx.membership_id).exists()
    return manager or recipient, manager


class AnnouncementDetailView(_Comms):
    allow_when_read_only = True

    def get(self, request, pk):
        a = Announcement.objects.select_related("sent_by__profile", "attachment").filter(id=pk).first()
        if a is None:
            raise NotFoundError()
        readable, manager = _can_see(self.authz, self.ctx, a)
        if not readable:
            raise NotFoundError()
        services.mark_read(a.id, self.ctx.membership_id)
        read_at = (
            AnnouncementRecipient.objects.filter(announcement=a, membership_id=self.ctx.membership_id)
            .values_list("read_at", flat=True)
            .first()
        )
        return Response(payload(a, report=manager, read_at=read_at))


def can_read_attachment(authz, ctx, f) -> bool:
    a = Announcement.objects.filter(id=f.owner_id).first()
    return bool(a) and _can_see(authz, ctx, a)[0]
