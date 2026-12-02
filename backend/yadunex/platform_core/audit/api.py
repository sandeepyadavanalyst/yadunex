from rest_framework import mixins, serializers

from yadunex.platform_core.common.api import TenantViewSet

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = [
            "id",
            "occurred_at",
            "actor_type",
            "actor_user_id",
            "actor_membership_id",
            "impersonator_user_id",
            "campus_id",
            "action",
            "entity_type",
            "entity_id",
            "changes",
            "context",
            "request_id",
            "ip",
        ]


class AuditLogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TenantViewSet):
    module_code = "audit"
    serializer_class = AuditLogSerializer
    permission_map = {"list": "audit.log.view", "retrieve": "audit.log.view"}
    FILTERS = ("action", "entity_type", "entity_id", "actor_user_id")

    def get_queryset(self):
        qs = self.scope_queryset(AuditLog.objects.order_by("-occurred_at", "-id"), "audit.log.view")
        for f in self.FILTERS:
            if value := self.request.query_params.get(f):
                qs = qs.filter(**{f: value})
        return qs
