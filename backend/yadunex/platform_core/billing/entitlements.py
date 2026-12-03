"""Entitlement engine (ADR-006, docs/06 §3, §6).

    effective(feature) = active override  >  plan version (+ add-ons)  >  nothing
    then trial caps (min) while trialing.

Resolved per tenant into a snapshot, cached and invalidated on every input change. Entitlements never
look at users or roles; RBAC never looks at plans.
"""

from __future__ import annotations

from django.core.cache import cache
from django.db import connection
from django.db.models import Q
from django.utils import timezone

from yadunex.platform_core.common.context import require_current
from yadunex.platform_core.common.errors import (
    EntitlementLimitReached,
    FeatureNotEntitled,
    QuotaExhausted,
)

from .features import all_features, default_value
from .models import EntitlementOverride, Subscription, UsageCounter

CACHE_TTL = 300


def _key(tenant_id) -> str:
    return f"t:{tenant_id}:ent"


def invalidate(tenant_id) -> None:
    cache.delete(_key(tenant_id))


def live_subscription(tenant_id) -> Subscription | None:
    return (
        Subscription.objects.select_related("plan_version__plan")
        .filter(tenant_id=tenant_id)
        .exclude(status="cancelled")
        .first()
    )


def _combine(kind: str, a, b):
    if kind in ("module", "boolean"):
        return bool(a) or bool(b)
    if a is None or b is None:  # unlimited wins
        return None
    return (a or 0) + (b or 0)


def build_snapshot(tenant_id) -> dict:
    features = all_features()
    values = {code: default_value(f) for code, f in features.items()}
    sub = live_subscription(tenant_id)
    if sub is not None:
        for e in sub.plan_version.entitlements.all():
            if e.feature_code in features:
                values[e.feature_code] = e.value
        for sa in sub.addons.select_related("addon"):
            for code, v in sa.addon.entitlements.items():
                f = features.get(code)
                if f is None:
                    continue
                inc = v * sa.quantity if f.kind in ("limit", "metered") and v is not None else v
                values[code] = _combine(f.kind, values[code], inc)
        if sub.status == Subscription.Status.TRIALING:
            for code, cap in (sub.plan_version.trial_limits or {}).items():
                if code in values and cap is not None:
                    values[code] = cap if values[code] is None else min(values[code], cap)
    now = timezone.now()
    for o in EntitlementOverride.objects.filter(tenant_id=tenant_id, revoked_at__isnull=True).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    ):
        if o.feature_code in features:
            values[o.feature_code] = o.value
    return {
        "plan": sub.plan_version.plan.code if sub else None,
        "plan_name": sub.plan_version.plan.name if sub else None,
        "plan_version": sub.plan_version.version_no if sub else None,
        "status": sub.status if sub else None,
        "features": values,
    }


def snapshot(tenant_id=None) -> dict:
    tenant_id = tenant_id or require_current().tenant_id
    snap = cache.get(_key(tenant_id))
    if snap is None:
        snap = build_snapshot(tenant_id)
        cache.set(_key(tenant_id), snap, CACHE_TTL)
    return snap


def value(code: str, tenant_id=None):
    return snapshot(tenant_id)["features"].get(code)


def module_entitled(module_code: str, tenant_id=None) -> bool:
    return bool(value(f"module:{module_code}", tenant_id))


def require_feature(code: str) -> None:
    if not value(code):
        raise FeatureNotEntitled(meta={"feature": code})


# --- hard limits ----------------------------------------------------------------------------------
def usage_counts() -> dict[str, int]:
    """Current stock usage for the active tenant (counted live: always exact, nothing to drift)."""
    from django.apps import apps

    from yadunex.platform_core.tenancy.models import Campus, Membership

    members = Membership.objects.exclude(status=Membership.Status.ENDED)
    if apps.is_installed("yadunex.modules.students"):  # students are records, with or without a login
        Student = apps.get_model("students", "Student")
        students = Student.objects.exclude(status__in=Student.INACTIVE).count()
    else:
        students = members.filter(member_type="student").count()
    return {
        "limit:max_campuses": Campus.objects.exclude(status=Campus.Status.ARCHIVED).count(),
        "limit:max_users": members.count(),
        "limit:max_students": students,
        "limit:max_faculty": members.filter(member_type="faculty").count(),
    }


_COUNTERS = {
    "limit:max_campuses": lambda: usage_counts()["limit:max_campuses"],
    "limit:max_users": lambda: usage_counts()["limit:max_users"],
    "limit:max_students": lambda: usage_counts()["limit:max_students"],
    "limit:max_faculty": lambda: usage_counts()["limit:max_faculty"],
}


def enforce_limit(code: str, increment: int = 1) -> None:
    """Call INSIDE the creating transaction, before the insert. A per-tenant/feature advisory lock
    serializes concurrent creators so the limit cannot be overshot by a race."""
    ctx = require_current()
    limit = value(code, ctx.tenant_id)
    if limit is None:
        return
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"quota:{ctx.tenant_id}:{code}"])
    current = _COUNTERS[code]()
    if current + increment > limit:
        feature = all_features()[code]
        raise EntitlementLimitReached(
            f"Your plan allows {limit} {feature.unit or feature.name.lower()}. "
            "Upgrade your plan or archive records you no longer use.",
            meta={"feature": code, "limit": limit, "current": current},
        )


# --- metered usage ---------------------------------------------------------------------------------
def period_key(now=None) -> str:
    return (now or timezone.now()).strftime("%Y-%m")


def consume(code: str, amount: int = 1) -> int:
    """Record metered usage for this month; refuse when the allowance would be exceeded."""
    ctx = require_current()
    allowance = value(code, ctx.tenant_id)
    counter, _ = UsageCounter.objects.select_for_update().get_or_create(
        tenant_id=ctx.tenant_id, feature_code=code, period_key=period_key()
    )
    if allowance is not None and counter.value + amount > allowance:
        raise QuotaExhausted(
            f"This month's allowance of {allowance} is used up.",
            meta={"feature": code, "allowance": allowance, "used": counter.value},
        )
    counter.value += amount
    counter.save(update_fields=["value", "updated_at"])
    return counter.value


def metered_usage(tenant_id) -> dict[str, int]:
    return dict(
        UsageCounter.objects.filter(tenant_id=tenant_id, period_key=period_key()).values_list("feature_code", "value")
    )


def usage_report(tenant_id) -> list[dict]:
    """Limits vs usage for display (tenant billing page and platform console)."""
    from yadunex.platform_core.common.context import tenant_context

    feats = all_features()
    snap = snapshot(tenant_id)
    with tenant_context(tenant_id):
        stock = usage_counts()
    metered = metered_usage(tenant_id)
    rows = []
    for code in [
        *stock,
        "metered:sms_messages",
        "metered:email_messages",
        "limit:storage_gb",
        "rate:api_requests_per_min",
    ]:
        f = feats[code]
        used = stock.get(code, metered.get(code, 0)) if f.kind in ("limit", "metered") else None
        if code == "limit:storage_gb":
            from yadunex.platform_core.files.services import GB, storage_used

            used = round(storage_used(tenant_id) / GB, 2)
        elif code == "rate:api_requests_per_min":
            used = None  # measured by gateway metrics (later phase)
        rows.append(
            {
                "feature": code,
                "name": f.name,
                "unit": f.unit,
                "kind": f.kind,
                "limit": snap["features"].get(code),
                "used": used,
            }
        )
    return rows
