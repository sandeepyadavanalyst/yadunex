"""Stable error codes rendered as RFC 9457 problem details (see docs/09-api-architecture.md §5.3)."""

import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import set_rollback

from .request_context import get_request_meta

log = logging.getLogger(__name__)


class DomainError(exceptions.APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "BAD_REQUEST"
    title = "Bad request"

    def __init__(self, detail: str | None = None, *, meta: dict | None = None, errors: list | None = None):
        super().__init__(detail or self.title)
        self.meta = meta or {}
        self.errors = errors or []


def _error(name, http_status, title):
    return type(name, (DomainError,), {"status_code": http_status, "code": name_to_code(name), "title": title})


def name_to_code(name: str) -> str:
    out = []
    for i, ch in enumerate(name):
        if ch.isupper() and i:
            out.append("_")
        out.append(ch.upper())
    return "".join(out)


InvalidCredentials = _error("InvalidCredentials", 401, "Invalid credentials")
MfaRequired = _error("MfaRequired", 401, "Multi-factor authentication required")
PermissionDeniedError = _error("PermissionDenied", 403, "You do not have permission to perform this action")
ModuleNotEntitled = _error("ModuleNotEntitled", 403, "This module is not included in your subscription")
ModuleDisabled = _error("ModuleDisabled", 403, "This module is disabled for your institute")
TenantReadOnly = _error("TenantReadOnly", 403, "Your institute is in read-only mode")
TenantContextRequired = _error("TenantContextRequired", 403, "Select an institute first")
TenantInactive = _error("TenantInactive", 403, "This institute is not active")
NotFoundError = _error("NotFound", 404, "Not found")
VersionConflict = _error("VersionConflict", 409, "The record was changed by someone else")
StateTransitionInvalid = _error("StateTransitionInvalid", 409, "This action is not allowed in the current state")
GuardianMatchUnconfirmed = _error(
    "GuardianMatchUnconfirmed", 409, "An applicant's guardian matches an existing guardian; confirm the link"
)
DependencyConflict = _error("DependencyConflict", 409, "This change conflicts with dependent records")
ValidationFailed = _error("ValidationFailed", 422, "Validation failed")
EntitlementLimitReached = _error("EntitlementLimitReached", 409, "Plan limit reached")
QuotaExhausted = _error("QuotaExhausted", 402, "Usage allowance exhausted")
FeatureNotEntitled = _error("FeatureNotEntitled", 403, "This feature is not included in your subscription")

_DRF_MAP = {
    exceptions.NotAuthenticated: (401, "AUTH_REQUIRED", "Authentication required"),
    exceptions.AuthenticationFailed: (401, "AUTH_INVALID", "Invalid or expired credentials"),
    exceptions.PermissionDenied: (403, "PERMISSION_DENIED", "You do not have permission to perform this action"),
    exceptions.NotFound: (404, "NOT_FOUND", "Not found"),
    exceptions.MethodNotAllowed: (405, "METHOD_NOT_ALLOWED", "Method not allowed"),
    exceptions.Throttled: (429, "RATE_LIMITED", "Too many requests"),
    exceptions.ParseError: (400, "MALFORMED_REQUEST", "Malformed request"),
    exceptions.UnsupportedMediaType: (415, "UNSUPPORTED_MEDIA_TYPE", "Unsupported media type"),
}


def _flatten(detail, prefix=""):
    errors = []
    if isinstance(detail, dict):
        for key, value in detail.items():
            errors.extend(_flatten(value, f"{prefix}.{key}" if prefix else str(key)))
    elif isinstance(detail, list):
        for i, value in enumerate(detail):
            if isinstance(value, (dict, list)):
                errors.extend(_flatten(value, f"{prefix}[{i}]"))
            else:
                errors.append(
                    {"field": prefix or None, "code": getattr(value, "code", "invalid"), "message": str(value)}
                )
    else:
        errors.append({"field": prefix or None, "code": getattr(detail, "code", "invalid"), "message": str(detail)})
    return errors


def problem(http_status: int, code: str, title: str, detail: str, request, errors=None, meta=None) -> Response:
    body = {
        "type": f"https://docs.yadunex.app/errors/{code.lower().replace('_', '-')}",
        "title": title,
        "status": http_status,
        "code": code,
        "detail": detail,
        "instance": request.path if request is not None else None,
        "request_id": get_request_meta().request_id,
    }
    if errors:
        body["errors"] = errors
    if meta:
        body["meta"] = meta
    return Response(body, status=http_status, content_type="application/problem+json")


def problem_exception_handler(exc, context):
    request = context.get("request")
    if not getattr(context.get("view"), "manages_own_transactions", False):
        set_rollback()  # never commit partial work from a failed request (ATOMIC_REQUESTS)
    if isinstance(exc, Http404):
        exc = NotFoundError()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = PermissionDeniedError()

    if isinstance(exc, DomainError):
        return problem(exc.status_code, exc.code, exc.title, str(exc.detail), request, exc.errors, exc.meta)
    if isinstance(exc, exceptions.ValidationError):
        return problem(
            422,
            "VALIDATION_FAILED",
            "Validation failed",
            "One or more fields are invalid.",
            request,
            _flatten(exc.detail),
        )
    for klass, (http_status, code, title) in _DRF_MAP.items():
        if isinstance(exc, klass):
            response = problem(http_status, code, title, str(exc.detail), request)
            if isinstance(exc, exceptions.Throttled) and exc.wait:
                response["Retry-After"] = str(int(exc.wait))
            return response
    if isinstance(exc, exceptions.APIException):
        return problem(exc.status_code, "ERROR", "Error", str(exc.detail), request)
    log.exception("Unhandled error", exc_info=exc)
    return None
