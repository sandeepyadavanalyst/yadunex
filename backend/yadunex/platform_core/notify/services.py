"""In-app notifications. Producers call `notify()` or `notify_holders()` inside their transaction; rows commit
(or roll back) with the business change. Delivery to email/SMS/push is a later concern of the comms module."""

import re

from django.db.models import Q
from django.utils import timezone

from yadunex.platform_core.common.context import require_current

from .models import Notification

_SAFE_LINK = re.compile(r"^/[A-Za-z0-9/_\-?=&.%]*$")
MAX_RECIPIENTS = 200


def notify(recipient_ids, *, kind, title, body="", link="", level=Notification.Level.INFO, source=None) -> int:
    """Create one notification per recipient (membership ids). `link` must be an app-relative path."""
    if link and (not _SAFE_LINK.match(link) or link.startswith("//")):
        raise ValueError("Notification links must be app-relative paths")
    require_current()
    source_type, source_id = source or ("", None)
    rows = [
        Notification(
            recipient_id=rid,
            kind=kind,
            level=level,
            title=title[:200],
            body=body[:1000],
            link=link,
            source_type=source_type,
            source_id=source_id,
        )
        for rid in dict.fromkeys(str(r) for r in recipient_ids if r)
    ][:MAX_RECIPIENTS]
    for n in rows:  # save() stamps the tenant from the context
        n.save()
    return len(rows)


def holders(permission: str, target, *, exclude=()) -> list[str]:
    """Active members who hold `permission` at a scope covering `target` (role or user grants)."""
    from yadunex.platform_core.rbac.authorizer import Authorizer, load_grants, pattern_matches
    from yadunex.platform_core.rbac.models import RoleAssignment, RolePermission, UserPermissionOverride
    from yadunex.platform_core.tenancy.models import Membership

    ctx = require_current()
    now = timezone.now()
    role_ids = {
        role_id
        for role_id, code in RolePermission.objects.filter(effect="allow", role__status="active").values_list(
            "role_id", "permission_code"
        )
        if pattern_matches(code, permission)
    }
    candidates = set(
        RoleAssignment.objects.filter(role_id__in=role_ids)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=now))
        .values_list("membership_id", flat=True)
    )
    candidates |= {
        m
        for m, code in UserPermissionOverride.objects.filter(effect="allow", revoked_at__isnull=True)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .values_list("membership_id", "permission_code")
        if pattern_matches(code, permission)
    }
    active = set(
        Membership.objects.filter(id__in=candidates, status=Membership.Status.ACTIVE).values_list("id", flat=True)
    )
    skip = {str(x) for x in exclude if x}
    out = []
    for membership_id in sorted(active, key=str):
        if str(membership_id) in skip:
            continue
        if Authorizer(ctx.tenant_id, membership_id, load_grants(membership_id)).allows(permission, target=target):
            out.append(str(membership_id))
        if len(out) >= MAX_RECIPIENTS:
            break
    return out


def notify_holders(permission: str, target, *, exclude=(), **kwargs) -> int:
    return notify(holders(permission, target, exclude=exclude), **kwargs)


def inbox(membership_id):
    return Notification.objects.filter(recipient_id=membership_id)


def mark_read(membership_id, ids=None) -> int:
    qs = inbox(membership_id).filter(read_at__isnull=True)
    if ids is not None:
        qs = qs.filter(id__in=ids)
    return qs.update(read_at=timezone.now())
