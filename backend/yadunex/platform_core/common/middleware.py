import re

from .context import _current
from .ids import uuid7
from .request_context import RequestMeta, reset_request_meta, set_request_meta

_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


class RequestContextMiddleware:
    """Assigns a request id, captures client metadata and guarantees no tenant context leaks
    between requests handled by the same worker thread."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-Id", "")
        request_id = incoming if _SAFE_REQUEST_ID.match(incoming) else str(uuid7())
        request.request_id = request_id
        meta = RequestMeta(
            request_id=request_id,
            ip=request.META.get("REMOTE_ADDR"),
            user_agent=request.headers.get("User-Agent", "")[:512],
        )
        token = set_request_meta(meta)
        tenant_token = _current.set(None)
        try:
            response = self.get_response(request)
        finally:
            _current.reset(tenant_token)
            reset_request_meta(token)
        response["X-Request-Id"] = request_id
        return response
