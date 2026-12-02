import jwt
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from yadunex.platform_core.common.context import activate

from . import tokens
from .models import AuthSession


class TokenAuthentication(BaseAuthentication):
    """Bearer access token → live session check → (optional) server-resolved tenant context.

    The token's `tid` is only a hint: the session row is authoritative and the membership is
    re-verified against the database on every request, so revocation and suspension apply immediately.
    """

    def authenticate_header(self, request):
        return 'Bearer realm="yadunex"'

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Malformed authorization header")
        try:
            claims = tokens.decode_access(parts[1].decode())
        except (jwt.PyJWTError, UnicodeDecodeError):
            raise AuthenticationFailed("Invalid or expired token") from None
        session = AuthSession.objects.select_related("user").filter(id=claims.get("sid")).first()
        now = timezone.now()
        if (
            session is None
            or session.revoked_at is not None
            or session.absolute_expires_at <= now
            or str(session.user_id) != claims["sub"]
            or not session.user.is_active
            or (str(session.tenant_id) if session.tenant_id else None) != claims.get("tid")
        ):
            raise AuthenticationFailed("Session is no longer valid")
        request.auth_session = session
        request.tenant_ctx = None
        if session.tenant_id:
            from yadunex.platform_core.tenancy.services import resolve_tenant_context

            ctx = resolve_tenant_context(session.user, session.tenant_id, request.get_host())
            activate(ctx)
            request.tenant_ctx = ctx
        return session.user, claims
