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

from .scopes import ScopeTarget, covers

ALL = "ALL"
NONE = "NONE"
CACHE_TTL = 300


def _or(a, b):
    if a == ALL or b == ALL:
        return ALL
    if a == NONE:
        return b
    if b == NONE:
        return a
    return a | b


def _and(a, b):
    if a == NONE or b == NONE:
        return NONE
    if a == ALL:
        return b
    if b == ALL:
        return a
    return a & b


def _not(a):
    if a == ALL:
        return NONE
    if a == NONE:
        return ALL
    return ~a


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
    from .scopes import RELATIONAL, expand_relational

    expansions: dict[str, list[tuple[str, str]]] = {}
    for code, effect, scope_type, scope_id in rows:
        if scope_type in RELATIONAL:
            # self/linked → concrete grants for exactly the related records (e.g. a guardian's linked students)
            if scope_type not in expansions:
                expansions[scope_type] = expand_relational(scope_type, membership_id)
            for concrete_type, concrete_id in expansions[scope_type]:
                grants.append(Grant(code, effect, concrete_type, str(concrete_id), "role"))
            continue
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
    def _relevant(self, code: str) -> list[Grant]:
        now = timezone.now()
        return [
            g for g in self.grants if pattern_matches(g.pattern, code) and (g.expires_at is None or g.expires_at > now)
        ]

    def allows(self, code: str, campus_id=None, *, target: ScopeTarget | None = None) -> bool:
        target = target or ScopeTarget.of_campus(campus_id)
        relevant = [g for g in self._relevant(code) if covers(g.scope_type, g.scope_id, target)]
        for source in ("user", "role"):
            effects = {g.effect for g in relevant if g.source == source}
            if "deny" in effects:
                return False
            if "allow" in effects:
                return True
        return False

    def query_filter(self, code: str, fields: dict[str, str]):
        """Translate grants into a queryset filter that applies EXACTLY the same precedence as `allows`:

            visible = ~UserDeny & (UserAllow | (RoleAllow & ~RoleDeny))

        `fields` maps scope types to ORM lookups on the queried model, e.g.
        {"campus": "campus_id", "section": "id", "org_unit": "program_level__program__org_unit__path"}.
        Returns ALL, NONE or a Q.
        """
        grants = self._relevant(code)

        def expr(source: str, effect: str):
            out = NONE
            for g in grants:
                if g.source != source or g.effect != effect:
                    continue
                if g.scope_type == "institute":
                    return ALL
                lookup = fields.get(g.scope_type)
                if lookup is None:
                    continue
                q = (
                    Q(**{f"{lookup}__contains": f"/{g.scope_id}/"})
                    if g.scope_type == "org_unit"
                    else Q(**{lookup: g.scope_id})
                )
                out = _or(out, q)
            return out

        ud, ua = expr("user", "deny"), expr("user", "allow")
        rd, ra = expr("role", "deny"), expr("role", "allow")
        return _and(_not(ud), _or(ua, _and(ra, _not(rd))))

    def has_any_allow(self, code: str) -> bool:
        return any(g.effect == "allow" for g in self._relevant(code))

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
        probe = {t: t for t in ("campus", "org_unit", "program", "section", "subject_offering", "student")}
        return self.query_filter(code, probe) != NONE

    def effective_codes(self, catalog_codes) -> list[str]:
        return sorted(c for c in catalog_codes if self.allows_anywhere(c))
