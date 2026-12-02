from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView

from .registry import providers

MIN_QUERY = 2
PER_GROUP = 5


class SearchView(TenantAPIView):
    """Search across every enabled module the caller can read. Results are filtered by the same scope rules as the
    module's own lists, so search never reveals a record the member couldn't open."""

    module_code = "institute"  # always on; each provider checks its own module
    allow_when_read_only = True

    def get(self, request):
        from yadunex.platform_core.modules import services as modules

        q = (request.query_params.get("q") or "").strip()[:100]
        if len(q) < MIN_QUERY:
            return Response({"query": q, "groups": []})
        groups = []
        for p in providers():
            if not modules.is_enabled(p.module_code):
                continue
            rows = p.search(self.authz, self.ctx, q, PER_GROUP)
            if rows:
                groups.append({"key": p.key, "label": p.label, "results": rows})
        return Response({"query": q, "groups": groups})
