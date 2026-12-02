from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView

from . import services


class ModuleListView(TenantAPIView):
    module_code = "modules"
    permission_map = {"get": "modules.module.view"}

    def get(self, request):
        self.require("modules.module.view")
        return Response({"data": services.tenant_catalog()})


class ModuleEnableView(TenantAPIView):
    module_code = "modules"
    permission_map = {"post": "modules.module.configure"}

    def post(self, request, code):
        self.require("modules.module.configure")
        enabled = services.enable(code, with_dependencies=bool(request.data.get("with_dependencies")))
        return Response({"enabled": enabled})


class ModuleDisableView(TenantAPIView):
    module_code = "modules"
    permission_map = {"post": "modules.module.configure"}

    def post(self, request, code):
        self.require("modules.module.configure")
        services.disable(code)
        return Response({"disabled": code})
