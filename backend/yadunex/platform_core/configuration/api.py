from rest_framework import serializers
from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView

from . import services


def _campus_param(request):
    raw = request.query_params.get("campus_id")
    if not raw:
        return None
    try:
        import uuid

        return uuid.UUID(str(raw))
    except ValueError:
        raise serializers.ValidationError({"campus_id": ["Invalid id."]}) from None


class SettingsListView(TenantAPIView):
    module_code = "config"
    permission_map = {"get": "config.setting.view"}

    def get(self, request):
        campus_id = _campus_param(request)
        self.require("config.setting.view", campus_id)
        return Response({"data": services.effective_settings(campus_id)})


class SettingWriteSerializer(serializers.Serializer):
    value = serializers.JSONField()
    campus_id = serializers.UUIDField(required=False, allow_null=True)
    override_mode = serializers.ChoiceField(choices=["override_allowed", "locked"], required=False)
    reason = serializers.CharField()


class SettingDetailView(TenantAPIView):
    module_code = "config"
    permission_map = {"get": "config.setting.view", "put": "config.setting.configure"}

    def get(self, request, key):
        campus_id = _campus_param(request)
        self.require("config.setting.view", campus_id)
        return Response(services.resolve(key, campus_id))

    def put(self, request, key):
        s = SettingWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        campus_id = d.get("campus_id")
        self.require("config.setting.configure", campus_id)
        if d.get("override_mode") and campus_id is None:
            self.require("config.setting.configure", None)
        services.set_value(
            key, d["value"], campus_id=campus_id, override_mode=d.get("override_mode"), reason=d["reason"]
        )
        return Response(services.resolve(key, campus_id))


class SettingHistoryView(TenantAPIView):
    module_code = "config"
    permission_map = {"get": "config.setting.view"}

    def get(self, request, key):
        campus_id = _campus_param(request)
        self.require("config.setting.view", campus_id)
        rows = services.history(key, campus_id)
        return Response(
            {
                "data": [
                    {
                        "version": r.version,
                        "value": r.value,
                        "override_mode": r.override_mode,
                        "is_current": r.is_current,
                        "reason": r.change_reason,
                        "changed_by_id": r.changed_by_id,
                        "changed_at": r.created_at,
                    }
                    for r in rows
                ]
            }
        )
