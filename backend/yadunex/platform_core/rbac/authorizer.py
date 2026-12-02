"""Permission evaluation (docs/05 §2).

effective = (user DENY → deny) > (user ALLOW → allow) > (role DENY → deny) > (role ALLOW → allow) > deny.
A grant applies to its scope node and everything below it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from yadunex.platform_core.common.context import TenantContext

ALL = "ALL"
CACHE_TTL = 300


@dataclass(frozen=True)
class Grant:
    pattern: str
    effect: str
    scope_type: str
    scope_id: str | None
    source: str  # "user" | "role"
    expires_at: datetime | None = None


def pattern_matches(pattern: str, code: str) -> bool:
    p, c = pattern.split("."), code.split(".")
    return len(p) == 3 and len(c) == 3 and all(a in ("*", b) for a, b in zip(p, c, strict=True))


def load_grants(membership_id) -> list[Grant]:
    from .models import RolePermission, UserPermissionOverride

    now = timezone.now()
    grants: list[Grant] = []
    rows = (
        # One filter() call so all assignment conditions apply to the SAME joined assignment row.
        RolePermission.objects.filter(
            Q(role__assignments__valid_to__isnull=True) | Q(role__assignments__valid_to__gt=now),
            role__status="active",
            role__assignments__membership_id=membership_id,
        ).values_list("permission_code", "effect", "role__assignments__scope_type", "role__assignments__scope_id")
    )
    for code, effect, scope_type, scope_id in rows:
        grants.append(Grant(code, effect, scope_type, str(scope_id) if scope_id else None, "role"))
    overrides = UserPermissionOverride.objects.filter(membership_id=membership_id, revoked_at__isnull=True).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    )
    for o in overrides:
        grants.append(
            Grant(
                o.permission_code, o.effect, o.scope_type, str(o.scope_id) if o.scope_id else None, "user", o.expires_at
            )
        )
    return grants


class Authorizer:
    def __init__(self, tenant_id: uuid.UUID, membership_id: uuid.UUID | None, grants: list[Grant]):
        self.tenant_id = tenant_id
        self.membership_id = membership_id
        self.grants = grants
        self._campus_ids: list[str] | None = None

    @classmethod
    def for_context(cls, ctx: TenantContext) -> Authorizer:
        from yadunex.platform_core.tenancy.models import Institute

        if ctx.membership_id is None:
            return cls(ctx.tenant_id, None, [])
        version = Institute.objects.filter(id=ctx.tenant_id).values_list("rbac_version", flat=True).first()
        key = f"t:{ctx.tenant_id}:perm:{ctx.membership_id}:{version}"
        grants = cache.get(key)
        if grants is None:
            grants = load_grants(ctx.membership_id)
            cache.set(key, grants, CACHE_TTL)
        return cls(ctx.tenant_id, ctx.membership_id, grants)

    # --- evaluation -----------------------------------------------------------------------------
    @staticmethod
    def _covers(grant: Grant, campus_id) -> bool:
        if grant.scope_type == "institute":
            return True
        if grant.scope_type == "campus":
            return campus_id is not None and grant.scope_id == str(campus_id)
        # org_unit/program/section/subject_offering/self/linked are resolved by module record policies.
        return False

    def allows(self, code: str, campus_id=None) -> bool:
        now = timezone.now()
        relevant = [
            g
            for g in self.grants
            if pattern_matches(g.pattern, code)
            and self._covers(g, campus_id)
            and (g.expires_at is None or g.expires_at > now)
        ]
        for source in ("user", "role"):
            effects = {g.effect for g in relevant if g.source == source}
            if "deny" in effects:
                return False
            if "allow" in effects:
                return True
        return False

    def campus_ids(self) -> list[str]:
        if self._campus_ids is None:
            from yadunex.platform_core.tenancy.models import Campus

            self._campus_ids = [str(c) for c in Campus.objects.values_list("id", flat=True)]
        return self._campus_ids

    def allowed_campuses(self, code: str):
        """ALL (institute-wide, including future campuses) or the explicit set of campus ids."""
        allowed = {c for c in self.campus_ids() if self.allows(code, c)}
        if self.allows(code, None) and allowed == set(self.campus_ids()):
            return ALL
        return allowed

    def allows_anywhere(self, code: str) -> bool:
        return self.allows(code, None) or any(self.allows(code, c) for c in self.campus_ids())

    def effective_codes(self, catalog_codes) -> list[str]:
        return sorted(c for c in catalog_codes if self.allows_anywhere(c))
