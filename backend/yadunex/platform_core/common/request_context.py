"""Per-request metadata (request id, IP, user agent) used by audit and logging."""

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class RequestMeta:
    request_id: str = ""
    ip: str | None = None
    user_agent: str = ""


_EMPTY = RequestMeta()
_meta: ContextVar[RequestMeta | None] = ContextVar("yx_request_meta", default=None)


def get_request_meta() -> RequestMeta:
    return _meta.get() or _EMPTY


def set_request_meta(meta: RequestMeta):
    return _meta.set(meta)


def reset_request_meta(token) -> None:
    _meta.reset(token)
