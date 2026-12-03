from rest_framework import serializers
from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView
from yadunex.platform_core.common.errors import PermissionDeniedError

from . import services


def _row(n):
    return {
        "id": str(n.id),
        "kind": n.kind,
        "level": n.level,
        "title": n.title,
        "body": n.body,
        "link": n.link,
        "created_at": n.created_at,
        "read_at": n.read_at,
    }


class _Mine(TenantAPIView):
    """Everyone may read their own inbox: no permission code, but always the caller's membership only."""

    module_code = "institute"  # always-on core service
    allow_when_read_only = True  # reading and dismissing notifications is not a business change

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if self.ctx.membership_id is None:
            raise PermissionDeniedError()


class NotificationListView(_Mine):
    def get(self, request):
        qs = services.inbox(self.ctx.membership_id).order_by("-created_at")
        if request.query_params.get("unread") in ("1", "true"):
            qs = qs.filter(read_at__isnull=True)
        try:
            limit = max(1, min(100, int(request.query_params.get("limit", 20))))
        except ValueError:
            limit = 20
        return Response(
            {
                "data": [_row(n) for n in qs[:limit]],
                "unread": services.inbox(self.ctx.membership_id).filter(read_at__isnull=True).count(),
            }
        )


class NotificationReadView(_Mine):
    def post(self, request):
        ids = request.data.get("ids")
        if ids is not None:
            ids = serializers.ListField(child=serializers.UUIDField(), max_length=200).run_validation(ids)
        updated = services.mark_read(self.ctx.membership_id, ids)
        return Response({"updated": updated})
