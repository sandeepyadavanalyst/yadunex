"""Server-side tenant context.

The tenant context is ALWAYS established on the server from an authenticated, active membership
(or explicitly by trusted platform code). It is never taken from client input.

Two things are kept in sync:
  * a ContextVar read by the ORM managers (application-layer isolation, L3/L4), and
  * transaction-local PostgreSQL settings `app.tenant_id` / `app.user_id` read by RLS policies (L5).
"""

from __future__ import annotations

import contextlib
import uuid
from collections.abc import Iterator
from contextvars import ContextVar, Token
from dataclasses import dataclass, field

from django.db import connections, transaction


class TenantContextMissing(RuntimeError):
    """Raised when tenant-scoped data is accessed without an established tenant context."""


@dataclass(frozen=True)
class TenantContext:
    tenant_id: uuid.UUID
    user_id: uuid.UUID | None = None
    membership_id: uuid.UUID | None = None
    read_only: bool = False
    impersonator_user_id: uuid.UUID | None = None
    extra: dict = field(default_factory=dict, compare=False, hash=False)


_current: ContextVar[TenantContext | None] = ContextVar("yx_tenant_context", default=None)


def get_current() -> TenantContext | None:
    return _current.get()


def require_current() -> TenantContext:
    ctx = _current.get()
    if ctx is None:
        raise TenantContextMissing("Tenant-scoped data accessed without a tenant context")
    return ctx


def set_db_context(tenant_id: uuid.UUID | None, user_id: uuid.UUID | None, using: str = "default") -> None:
    """Set the RLS GUCs for the current transaction (is_local=true → safe with PgBouncer txn pooling)."""
    with connections[using].cursor() as cur:
        cur.execute(
            "SELECT set_config('app.tenant_id', %s, true), set_config('app.user_id', %s, true)",
            [str(tenant_id) if tenant_id else "", str(user_id) if user_id else ""],
        )


def activate(ctx: TenantContext | None) -> Token:
    """Activate a context for the remainder of the current transaction (used by request auth)."""
    token = _current.set(ctx)
    set_db_context(ctx.tenant_id if ctx else None, ctx.user_id if ctx else None)
    return token


def deactivate(token: Token | None = None) -> None:
    if token is not None:
        _current.reset(token)
    else:
        _current.set(None)
    conn = connections["default"]
    if conn.connection is not None and conn.in_atomic_block and not conn.needs_rollback:
        try:
            set_db_context(None, None)
        except Exception:  # noqa: BLE001,S110 - transaction is being torn down anyway
            pass


@contextlib.contextmanager
def tenant_context(
    tenant_id: uuid.UUID,
    *,
    user_id: uuid.UUID | None = None,
    membership_id: uuid.UUID | None = None,
    read_only: bool = False,
) -> Iterator[TenantContext]:
    """Run a block inside a tenant context and a DB transaction (savepoint if nested).

    Used by trusted server code: platform onboarding, background jobs, management commands.
    """
    previous = _current.get()
    ctx = TenantContext(tenant_id=tenant_id, user_id=user_id, membership_id=membership_id, read_only=read_only)
    with transaction.atomic():
        token = _current.set(ctx)
        set_db_context(ctx.tenant_id, ctx.user_id)
        try:
            yield ctx
        except BaseException:
            # The savepoint rollback also reverts the transaction-local GUCs; don't touch the
            # (possibly aborted) connection here.
            _current.reset(token)
            raise
        _current.reset(token)
        set_db_context(previous.tenant_id if previous else None, previous.user_id if previous else None)


@contextlib.contextmanager
def user_db_context(user_id: uuid.UUID) -> Iterator[None]:
    """Expose only the given user's own memberships (membership RLS policy) without a tenant."""
    with transaction.atomic():
        set_db_context(None, user_id)
        yield
        prev = _current.get()
        set_db_context(prev.tenant_id if prev else None, prev.user_id if prev else None)
