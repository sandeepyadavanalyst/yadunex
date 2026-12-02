"""Audit trail (FR-AUD-001/002). Every tenant row is hash-chained to the previous row of that tenant."""

import hashlib
import json

from django.db import connection
from django.utils import timezone

from yadunex.platform_core.common.context import require_current
from yadunex.platform_core.common.request_context import get_request_meta

from .models import AuditLog, PlatformAuditLog

_MASK_KEYS = ("password", "secret", "token", "otp", "code_hash")


def mask(value):
    if isinstance(value, dict):
        return {k: ("***" if any(m in k.lower() for m in _MASK_KEYS) else mask(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v) for v in value]
    return value


def _canonical(row: dict) -> str:
    return json.dumps(row, sort_keys=True, default=str, separators=(",", ":"))


def _row_payload(entry) -> dict:
    return {
        "tenant": str(entry.tenant_id),
        "occurred_at": entry.occurred_at.isoformat(),
        "actor_user_id": str(entry.actor_user_id or ""),
        "actor_membership_id": str(entry.actor_membership_id or ""),
        "action": entry.action,
        "entity_type": entry.entity_type,
        "entity_id": entry.entity_id,
        "changes": entry.changes,
        "context": entry.context,
    }


def _hash(prev_hash: str, payload: dict) -> str:
    return hashlib.sha256((prev_hash + _canonical(payload)).encode()).hexdigest()


def diff(before: dict, after: dict) -> dict:
    keys = set(before) | set(after)
    return {k: [before.get(k), after.get(k)] for k in sorted(keys) if before.get(k) != after.get(k)}


def record(
    action: str, entity_type: str, entity_id="", *, changes=None, context=None, campus_id=None, actor_type: str = "user"
) -> AuditLog:
    ctx = require_current()
    meta = get_request_meta()
    with connection.cursor() as cur:  # serialize chain appends per tenant
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"audit:{ctx.tenant_id}"])
    prev_hash = AuditLog.objects.order_by("-occurred_at", "-id").values_list("hash", flat=True).first() or ""
    entry = AuditLog(
        tenant_id=ctx.tenant_id,
        occurred_at=timezone.now(),
        actor_type=actor_type,
        actor_user_id=ctx.user_id,
        actor_membership_id=ctx.membership_id,
        impersonator_user_id=ctx.impersonator_user_id,
        campus_id=campus_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id or ""),
        changes=json.loads(_canonical(mask(changes or {}))),
        context=json.loads(_canonical(mask(context or {}))),
        request_id=meta.request_id,
        ip=meta.ip,
        user_agent=meta.user_agent,
        prev_hash=prev_hash,
    )
    entry.hash = _hash(prev_hash, _row_payload(entry))
    entry.save()
    return entry


def verify_chain() -> bool:
    """Recompute the current tenant's chain. False means tampering or corruption."""
    prev = ""
    for entry in AuditLog.objects.order_by("occurred_at", "id"):
        if entry.prev_hash != prev or entry.hash != _hash(prev, _row_payload(entry)):
            return False
        prev = entry.hash
    return True


def platform_record(
    action: str,
    entity_type: str,
    entity_id="",
    *,
    actor_user_id=None,
    target_tenant_id=None,
    changes=None,
    context=None,
) -> PlatformAuditLog:
    meta = get_request_meta()
    return PlatformAuditLog.objects.create(
        actor_user_id=actor_user_id,
        target_tenant_id=target_tenant_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id or ""),
        changes=mask(changes or {}),
        context=mask(context or {}),
        request_id=meta.request_id,
        ip=meta.ip,
    )
