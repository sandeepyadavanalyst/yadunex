"""Subscription lifecycle, plan changes, invoicing and the billing cycle (docs/06 §5, §7)."""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.errors import (
    NotFoundError,
    StateTransitionInvalid,
    ValidationFailed,
)

from . import entitlements
from .features import all_features
from .models import (
    PERIOD_MONTHS,
    Addon,
    Invoice,
    InvoiceLine,
    InvoiceSequence,
    Payment,
    Plan,
    PlanEntitlement,
    PlanPrice,
    PlanVersion,
    Subscription,
    SubscriptionAddon,
    SubscriptionEvent,
)

S = Subscription.Status
CENT = Decimal("0.01")


def _cfg(key):
    return settings.YX_BILLING[key]


def add_months(dt: datetime, months: int) -> datetime:
    month = dt.month - 1 + months
    year = dt.year + month // 12
    month = month % 12 + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


# --- plan catalog ---------------------------------------------------------------------------------
def published_version(plan_code: str) -> PlanVersion:
    v = (
        PlanVersion.objects.select_related("plan")
        .filter(plan__code=plan_code, plan__active=True, status=PlanVersion.Status.PUBLISHED)
        .order_by("-version_no")
        .first()
    )
    if v is None:
        raise ValidationFailed(errors=[{"field": "plan_code", "code": "unknown", "message": "No published plan"}])
    return v


@transaction.atomic
def create_draft_version(plan: Plan, actor_user_id) -> PlanVersion:
    if plan.versions.filter(status=PlanVersion.Status.DRAFT).exists():
        raise StateTransitionInvalid("This plan already has a draft version")
    latest = plan.versions.order_by("-version_no").first()
    draft = PlanVersion.objects.create(
        plan=plan,
        version_no=(latest.version_no + 1) if latest else 1,
        trial_days=latest.trial_days if latest else 0,
        trial_limits=latest.trial_limits if latest else {},
    )
    if latest:
        PlanEntitlement.objects.bulk_create(
            [
                PlanEntitlement(plan_version=draft, feature_code=e.feature_code, value=e.value)
                for e in latest.entitlements.all()
            ]
        )
        PlanPrice.objects.bulk_create(
            [
                PlanPrice(
                    plan_version=draft,
                    currency=p.currency,
                    billing_period=p.billing_period,
                    pricing_model=p.pricing_model,
                    unit_amount=p.unit_amount,
                )
                for p in latest.prices.all()
            ]
        )
    audit.platform_record(
        "plan.version.draft",
        "billing.plan_version",
        draft.id,
        actor_user_id=actor_user_id,
        changes={"plan": plan.code, "version": draft.version_no},
    )
    return draft


def _validate_entitlements(values: dict) -> None:
    feats = all_features()
    errors = []
    for code, v in values.items():
        f = feats.get(code)
        if f is None:
            errors.append({"field": code, "code": "unknown_feature", "message": "Unknown feature"})
        elif f.kind in ("module", "boolean") and not isinstance(v, bool):
            errors.append({"field": code, "code": "invalid", "message": "Must be true or false"})
        elif (
            f.kind in ("limit", "metered")
            and v is not None
            and (not isinstance(v, int) or isinstance(v, bool) or v < 0)
        ):
            errors.append({"field": code, "code": "invalid", "message": "Must be a non-negative integer or null"})
    if errors:
        raise ValidationFailed(errors=errors)


@transaction.atomic
def update_draft(
    version: PlanVersion,
    *,
    entitlements_: dict | None = None,
    prices: list | None = None,
    trial_days: int | None = None,
    trial_limits: dict | None = None,
    actor_user_id=None,
) -> PlanVersion:
    version = PlanVersion.objects.select_for_update().get(pk=version.pk)
    if version.status != PlanVersion.Status.DRAFT:
        raise StateTransitionInvalid("Published plan versions are immutable; create a new draft")
    if entitlements_ is not None:
        _validate_entitlements(entitlements_)
        for code, v in entitlements_.items():
            PlanEntitlement.objects.update_or_create(plan_version=version, feature_code=code, defaults={"value": v})
    if trial_limits is not None:
        _validate_entitlements(trial_limits)
        version.trial_limits = trial_limits
    if trial_days is not None:
        version.trial_days = trial_days
    if prices is not None:
        version.prices.all().delete()
        PlanPrice.objects.bulk_create([PlanPrice(plan_version=version, **p) for p in prices])
    version.save()
    audit.platform_record(
        "plan.version.update",
        "billing.plan_version",
        version.id,
        actor_user_id=actor_user_id,
        changes={
            "entitlements": entitlements_,
            "prices": [{**p, "unit_amount": str(p["unit_amount"])} for p in (prices or [])],
            "trial_days": trial_days,
        },
    )
    return version


@transaction.atomic
def publish_version(version: PlanVersion, actor_user_id) -> PlanVersion:
    version = PlanVersion.objects.select_for_update().get(pk=version.pk)
    if version.status != PlanVersion.Status.DRAFT:
        raise StateTransitionInvalid("Only drafts can be published")
    if not version.prices.exists():
        raise ValidationFailed("A plan version needs at least one price")
    version.plan.versions.filter(status=PlanVersion.Status.PUBLISHED).update(status=PlanVersion.Status.RETIRED)
    version.status = PlanVersion.Status.PUBLISHED
    version.published_at = timezone.now()
    version.save()
    audit.platform_record(
        "plan.version.publish",
        "billing.plan_version",
        version.id,
        actor_user_id=actor_user_id,
        changes={"plan": version.plan.code, "version": version.version_no},
    )
    return version


def price_for(version: PlanVersion, currency: str, period: str) -> PlanPrice:
    price = version.prices.filter(currency=currency, billing_period=period).first()
    if price is None:
        raise ValidationFailed(f"{version.plan.name} has no {period} price in {currency}")
    return price


# --- lifecycle ------------------------------------------------------------------------------------
INSTITUTE_STATUS = {
    S.TRIALING: "trialing",
    S.ACTIVE: "active",
    S.PAST_DUE: "active",
    S.GRACE: "active",
    S.SUSPENDED: "suspended",
    S.EXPIRED: "suspended",
    S.CANCELLED: "suspended",
}


def sync_institute_status(sub: Subscription) -> None:
    """The institute's operational status follows its subscription unless platform staff placed a hold."""
    from yadunex.platform_core.tenancy.models import Institute

    inst = Institute.objects.select_for_update().get(pk=sub.tenant_id)
    if inst.status_hold:
        return
    target = INSTITUTE_STATUS[sub.status]
    if inst.status != target:
        old = inst.status
        inst.status = target
        inst.status_reason = f"subscription {sub.status}"
        inst.save(update_fields=["status", "status_reason", "updated_at"])
        audit.platform_record(
            "institute.status",
            "tenancy.institute",
            inst.id,
            target_tenant_id=inst.id,
            changes={"status": [old, target]},
            context={"reason": f"subscription {sub.status}"},
        )


def _event(sub: Subscription, event: str, from_status: str, *, reason="", actor_user_id=None, **detail):
    SubscriptionEvent.objects.create(
        subscription=sub,
        event=event,
        from_status=from_status,
        to_status=sub.status,
        reason=reason,
        actor_user_id=actor_user_id,
        detail=detail,
    )
    audit.platform_record(
        f"subscription.{event}",
        "billing.subscription",
        sub.id,
        actor_user_id=actor_user_id,
        target_tenant_id=sub.tenant_id,
        changes={"status": [from_status, sub.status], **detail},
        context={"reason": reason} if reason else {},
    )


ALLOWED = {
    "activate": {S.TRIALING, S.PAST_DUE, S.GRACE, S.SUSPENDED, S.EXPIRED},
    "mark_past_due": {S.ACTIVE},
    "enter_grace": {S.PAST_DUE},
    "suspend": {S.PAST_DUE, S.GRACE},
    "expire": {S.TRIALING},
    "cancel": {S.TRIALING, S.ACTIVE, S.PAST_DUE, S.GRACE, S.SUSPENDED, S.EXPIRED},
}
TARGET = {
    "activate": S.ACTIVE,
    "mark_past_due": S.PAST_DUE,
    "enter_grace": S.GRACE,
    "suspend": S.SUSPENDED,
    "expire": S.EXPIRED,
    "cancel": S.CANCELLED,
}


def transition(sub: Subscription, event: str, *, reason: str = "", actor_user_id=None, now=None, **detail):
    if sub.status not in ALLOWED[event]:
        raise StateTransitionInvalid(f"Cannot {event.replace('_', ' ')} a {sub.status} subscription")
    now = now or timezone.now()
    old = sub.status
    sub.status = TARGET[event]
    if event == "enter_grace":
        sub.grace_ends_at = now + timedelta(days=_cfg("GRACE_DAYS"))
    if event in ("activate", "cancel"):
        sub.grace_ends_at = None
    if event == "cancel":
        sub.ended_at = now
    sub.save()
    _event(sub, event, old, reason=reason, actor_user_id=actor_user_id, **detail)
    entitlements.invalidate(sub.tenant_id)
    sync_institute_status(sub)
    return sub


@transaction.atomic
def start_subscription(
    tenant_id, *, plan_code: str, billing_period: str = "monthly", currency: str = "USD", actor_user_id=None, now=None
) -> Subscription:
    now = now or timezone.now()
    if Subscription.objects.filter(tenant_id=tenant_id).exclude(status=S.CANCELLED).exists():
        raise StateTransitionInvalid("This institute already has a subscription; change its plan instead")
    version = published_version(plan_code)
    price = price_for(version, currency, billing_period)
    trial = version.trial_days > 0
    end = now + timedelta(days=version.trial_days) if trial else add_months(now, PERIOD_MONTHS[billing_period])
    sub = Subscription.objects.create(
        tenant_id=tenant_id,
        plan_version=version,
        status=S.TRIALING if trial else S.ACTIVE,
        billing_period=billing_period,
        currency=currency,
        current_period_start=now,
        current_period_end=end,
        trial_ends_at=end if trial else None,
    )
    _event(sub, "start", "", actor_user_id=actor_user_id, plan=plan_code, billing_period=billing_period)
    if not trial and price.unit_amount > 0:
        issue_invoice(sub, _plan_lines(sub, version, now, end), period_start=now, period_end=end, now=now)
    entitlements.invalidate(tenant_id)
    sync_institute_status(sub)
    return sub


def _check_fits(tenant_id, version: PlanVersion) -> list[dict]:
    """Current usage above the new plan's hard limits (allowed, but the tenant becomes over-limit)."""
    from yadunex.platform_core.common.context import tenant_context

    with tenant_context(tenant_id):
        usage = entitlements.usage_counts()
    limits = {e.feature_code: e.value for e in version.entitlements.all()}
    return [
        {"feature": k, "limit": limits.get(k), "current": v}
        for k, v in usage.items()
        if limits.get(k) is not None and v > limits[k]
    ]


def _monthly_equivalent(amount: Decimal, period: str) -> Decimal:
    return (amount / PERIOD_MONTHS[period]).quantize(CENT, ROUND_HALF_UP)


@transaction.atomic
def change_plan(
    sub: Subscription, plan_code: str, *, billing_period: str | None = None, actor_user_id=None, now=None
) -> dict:
    """Upgrade = immediate with proration. Downgrade = scheduled for period end (docs/06 §5.1)."""
    now = now or timezone.now()
    sub = Subscription.objects.select_for_update().get(pk=sub.pk)
    if sub.status == S.CANCELLED:
        raise StateTransitionInvalid("Cannot change the plan of a cancelled subscription")
    new_version = published_version(plan_code)
    period = billing_period or sub.billing_period
    new_price = price_for(new_version, sub.currency, period)
    old_price = sub.plan_version.prices.filter(currency=sub.currency, billing_period=sub.billing_period).first()
    old_monthly = _monthly_equivalent(old_price.unit_amount, sub.billing_period) if old_price else Decimal(0)
    new_monthly = _monthly_equivalent(new_price.unit_amount, period)
    over_limit = _check_fits(sub.tenant_id, new_version)
    is_upgrade = sub.status in (S.TRIALING, S.EXPIRED) or new_monthly >= old_monthly

    if not is_upgrade:
        sub.scheduled_plan_version = new_version
        sub.save(update_fields=["scheduled_plan_version", "updated_at"])
        _event(
            sub,
            "downgrade_scheduled",
            sub.status,
            actor_user_id=actor_user_id,
            plan=plan_code,
            effective_at=sub.current_period_end.isoformat(),
        )
        return {"effective": "period_end", "effective_at": sub.current_period_end, "over_limit": over_limit}

    old_version = sub.plan_version
    from_trial = sub.status in (S.TRIALING, S.EXPIRED)
    sub.plan_version = new_version
    sub.scheduled_plan_version = None
    invoice = None
    if from_trial or period != sub.billing_period:
        # New paid term starts now.
        sub.billing_period = period
        sub.current_period_start = now
        sub.current_period_end = add_months(now, PERIOD_MONTHS[period])
        sub.trial_ends_at = None
        sub.save()
        if new_price.unit_amount > 0:
            invoice = issue_invoice(
                sub,
                _plan_lines(sub, new_version, now, sub.current_period_end),
                period_start=now,
                period_end=sub.current_period_end,
                now=now,
            )
        if sub.status != S.ACTIVE:
            transition(sub, "activate", reason="plan purchased", actor_user_id=actor_user_id, now=now)
    else:
        sub.save()
        remaining = (sub.current_period_end - now) / (sub.current_period_end - sub.current_period_start)
        remaining = Decimal(str(max(0.0, min(1.0, remaining))))
        diff = (new_price.unit_amount - (old_price.unit_amount if old_price else Decimal(0))) * remaining
        diff = diff.quantize(CENT, ROUND_HALF_UP)
        if diff > 0:
            invoice = issue_invoice(
                sub,
                [
                    {
                        "kind": "proration",
                        "description": f"Upgrade {old_version.plan.name} → {new_version.plan.name} "
                        f"({(remaining * 100).quantize(Decimal('1'))}% of period remaining)",
                        "quantity": Decimal(1),
                        "unit_amount": diff,
                    }
                ],
                period_start=now,
                period_end=sub.current_period_end,
                now=now,
            )
    _event(sub, "upgrade", sub.status, actor_user_id=actor_user_id, plan=plan_code, from_plan=old_version.plan.code)
    entitlements.invalidate(sub.tenant_id)
    return {"effective": "now", "invoice": invoice.number if invoice else None, "over_limit": over_limit}


@transaction.atomic
def set_addon(sub: Subscription, addon_code: str, quantity: int, *, actor_user_id=None) -> None:
    addon = Addon.objects.filter(code=addon_code, active=True).first()
    if addon is None:
        raise NotFoundError("Unknown add-on")
    if quantity <= 0:
        SubscriptionAddon.objects.filter(subscription=sub, addon=addon).delete()
    else:
        SubscriptionAddon.objects.update_or_create(subscription=sub, addon=addon, defaults={"quantity": quantity})
    _event(sub, "addon", sub.status, actor_user_id=actor_user_id, addon=addon_code, quantity=quantity)
    entitlements.invalidate(sub.tenant_id)


@transaction.atomic
def cancel(sub: Subscription, *, at_period_end: bool, reason: str, actor_user_id=None, now=None) -> Subscription:
    if not reason.strip():
        raise ValidationFailed(errors=[{"field": "reason", "code": "required", "message": "A reason is required"}])
    sub = Subscription.objects.select_for_update().get(pk=sub.pk)
    if at_period_end and sub.status in (S.ACTIVE, S.PAST_DUE, S.GRACE):
        sub.cancel_at_period_end = True
        sub.save(update_fields=["cancel_at_period_end", "updated_at"])
        _event(sub, "cancel_scheduled", sub.status, reason=reason, actor_user_id=actor_user_id)
        return sub
    return transition(sub, "cancel", reason=reason, actor_user_id=actor_user_id, now=now)


@transaction.atomic
def reactivate(tenant_id, *, plan_code: str | None, reason: str, actor_user_id=None, now=None) -> Subscription:
    """Resume a suspended subscription, or start a new one after cancellation (data was never deleted)."""
    now = now or timezone.now()
    sub = entitlements.live_subscription(tenant_id)
    if sub is None:
        last = Subscription.objects.filter(tenant_id=tenant_id).order_by("-created_at").first()
        return start_subscription(
            tenant_id,
            plan_code=plan_code or (last.plan_version.plan.code if last else "basic"),
            billing_period=last.billing_period if last else "monthly",
            currency=last.currency if last else "USD",
            actor_user_id=actor_user_id,
            now=now,
        )
    if sub.cancel_at_period_end:
        sub.cancel_at_period_end = False
        sub.save(update_fields=["cancel_at_period_end", "updated_at"])
        _event(sub, "cancel_revoked", sub.status, reason=reason, actor_user_id=actor_user_id)
    if sub.status in (S.SUSPENDED, S.EXPIRED, S.PAST_DUE, S.GRACE):
        transition(sub, "activate", reason=reason, actor_user_id=actor_user_id, now=now)
    return sub


# --- invoicing ------------------------------------------------------------------------------------
def _fiscal_year(now: datetime) -> str:
    start = _cfg("FISCAL_YEAR_START_MONTH")
    y = now.year if now.month >= start else now.year - 1
    return f"{y}-{str(y + 1)[-2:]}" if start != 1 else str(y)


def next_invoice_number(now: datetime) -> str:
    issuer, fy = _cfg("ISSUER_CODE"), _fiscal_year(now)
    InvoiceSequence.objects.get_or_create(issuer=issuer, fiscal_year=fy)
    seq = InvoiceSequence.objects.select_for_update().get(issuer=issuer, fiscal_year=fy)
    n = seq.next_value
    seq.next_value = n + 1
    seq.save(update_fields=["next_value"])
    return f"{issuer}/{fy}/{n:06d}"


def _quantity_for(price: PlanPrice, tenant_id) -> Decimal:
    if price.pricing_model == PlanPrice.Model.FLAT:
        return Decimal(1)
    from yadunex.platform_core.common.context import tenant_context

    with tenant_context(tenant_id):
        usage = entitlements.usage_counts()
    key = "limit:max_campuses" if price.pricing_model == PlanPrice.Model.PER_CAMPUS else "limit:max_students"
    return Decimal(max(1, usage[key]))


def _plan_lines(sub: Subscription, version: PlanVersion, start, end) -> list[dict]:
    price = price_for(version, sub.currency, sub.billing_period)
    lines = [
        {
            "kind": "plan",
            "description": f"{version.plan.name} plan ({sub.billing_period}) "
            f"{start.date().isoformat()} – {end.date().isoformat()}",
            "quantity": _quantity_for(price, sub.tenant_id),
            "unit_amount": price.unit_amount,
        }
    ]
    for sa in sub.addons.select_related("addon"):
        for p in sa.addon.prices:
            if p["currency"] == sub.currency and p["billing_period"] == sub.billing_period:
                lines.append(
                    {
                        "kind": "addon",
                        "description": sa.addon.name,
                        "quantity": Decimal(sa.quantity),
                        "unit_amount": Decimal(p["unit_amount"]),
                    }
                )
    return lines


def _tax(subtotal: Decimal) -> tuple[Decimal, dict]:
    tax = _cfg("TAX")
    if not tax:
        return Decimal("0.00"), {}
    rate = Decimal(str(tax["rate"]))
    return (subtotal * rate / 100).quantize(CENT, ROUND_HALF_UP), {"name": tax["name"], "rate": str(rate)}


@transaction.atomic
def issue_invoice(sub: Subscription, lines: list[dict], *, period_start=None, period_end=None, now=None) -> Invoice:
    now = now or timezone.now()
    priced = []
    for line in lines:
        amount = (Decimal(line["quantity"]) * Decimal(line["unit_amount"])).quantize(CENT, ROUND_HALF_UP)
        priced.append({**line, "amount": amount})
    subtotal = sum((line["amount"] for line in priced), Decimal("0.00"))
    tax_total, tax_details = _tax(subtotal)
    invoice = Invoice.objects.create(
        tenant_id=sub.tenant_id,
        subscription=sub,
        number=next_invoice_number(now),
        currency=sub.currency,
        subtotal=subtotal,
        tax_total=tax_total,
        total=subtotal + tax_total,
        tax_details=tax_details,
        period_start=period_start,
        period_end=period_end,
        issued_at=now,
        due_at=now + timedelta(days=_cfg("PAYMENT_TERMS_DAYS")),
    )
    InvoiceLine.objects.bulk_create([InvoiceLine(invoice=invoice, **line) for line in priced])
    audit.platform_record(
        "invoice.issue",
        "billing.invoice",
        invoice.id,
        target_tenant_id=sub.tenant_id,
        changes={"number": invoice.number, "total": str(invoice.total)},
    )
    return invoice


@transaction.atomic
def record_payment(
    invoice: Invoice, *, amount: Decimal, method: str, reference: str, actor_user_id=None, now=None
) -> Payment:
    now = now or timezone.now()
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if invoice.status != Invoice.Status.ISSUED:
        raise StateTransitionInvalid(f"Invoice is {invoice.status}")
    if amount <= 0 or amount > invoice.balance:
        raise ValidationFailed(
            errors=[
                {"field": "amount", "code": "invalid", "message": f"Amount must be between 0.01 and {invoice.balance}"}
            ]
        )
    if Payment.objects.filter(method=method, reference=reference).exists():
        raise ValidationFailed(
            errors=[
                {"field": "reference", "code": "unique", "message": "A payment with this reference is already recorded"}
            ]
        )
    payment = Payment.objects.create(
        invoice=invoice,
        amount=amount,
        method=method,
        reference=reference,
        received_at=now,
        recorded_by_id=actor_user_id,
    )
    invoice.amount_paid += amount
    if invoice.amount_paid == invoice.total:
        invoice.status = Invoice.Status.PAID
        invoice.paid_at = now
    invoice.save()
    audit.platform_record(
        "invoice.payment",
        "billing.invoice",
        invoice.id,
        actor_user_id=actor_user_id,
        target_tenant_id=invoice.tenant_id,
        changes={"amount": str(amount), "method": method, "status": invoice.status},
    )
    sub = Subscription.objects.select_for_update().get(pk=invoice.subscription_id)
    if sub.status in (S.PAST_DUE, S.GRACE, S.SUSPENDED) and not overdue_invoices(sub, now).exists():
        transition(sub, "activate", reason=f"payment {reference}", actor_user_id=actor_user_id, now=now)
    return payment


@transaction.atomic
def void_invoice(invoice: Invoice, *, reason: str, actor_user_id=None) -> Invoice:
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if invoice.status != Invoice.Status.ISSUED or invoice.amount_paid > 0:
        raise StateTransitionInvalid("Only unpaid issued invoices can be voided")
    if not reason.strip():
        raise ValidationFailed(errors=[{"field": "reason", "code": "required", "message": "A reason is required"}])
    invoice.status = Invoice.Status.VOID
    invoice.void_reason = reason
    invoice.save()
    audit.platform_record(
        "invoice.void",
        "billing.invoice",
        invoice.id,
        actor_user_id=actor_user_id,
        target_tenant_id=invoice.tenant_id,
        context={"reason": reason},
    )
    return invoice


def overdue_invoices(sub: Subscription, now):
    return sub.invoices.filter(status=Invoice.Status.ISSUED, due_at__lt=now)


# --- billing cycle (run daily by the scheduler) ------------------------------------------------------
def run_cycle(now=None) -> list[str]:
    """Idempotent daily pass: trial expiry, renewals, scheduled changes, dunning. Returns a log."""
    now = now or timezone.now()
    log: list[str] = []
    ids = list(Subscription.objects.exclude(status=S.CANCELLED).values_list("id", flat=True))
    for sub_id in ids:
        with transaction.atomic():
            sub = Subscription.objects.select_for_update().select_related("plan_version__plan").get(pk=sub_id)
            log.extend(_cycle_one(sub, now))
    return log


def _cycle_one(sub: Subscription, now) -> list[str]:
    out = []
    tag = f"{sub.tenant_id}"
    if sub.status == S.TRIALING and sub.trial_ends_at and sub.trial_ends_at <= now:
        transition(sub, "expire", reason="trial ended", now=now)
        return [f"{tag}: trial expired"]
    if sub.status in (S.ACTIVE, S.PAST_DUE, S.GRACE) and sub.current_period_end <= now:
        if sub.cancel_at_period_end or not sub.auto_renew:
            transition(sub, "cancel", reason="cancelled at period end", now=now)
            return [f"{tag}: cancelled at period end"]
        if sub.scheduled_plan_version_id:
            old = sub.plan_version.plan.code
            sub.plan_version = sub.scheduled_plan_version
            sub.scheduled_plan_version = None
            _event(sub, "downgrade", sub.status, plan=sub.plan_version.plan.code, from_plan=old)
            out.append(f"{tag}: downgraded {old} → {sub.plan_version.plan.code}")
        start = sub.current_period_end
        sub.current_period_start = start
        sub.current_period_end = add_months(start, PERIOD_MONTHS[sub.billing_period])
        sub.save()
        entitlements.invalidate(sub.tenant_id)
        lines = _plan_lines(sub, sub.plan_version, start, sub.current_period_end)
        if sum(Decimal(line["quantity"]) * Decimal(line["unit_amount"]) for line in lines) > 0:
            inv = issue_invoice(sub, lines, period_start=start, period_end=sub.current_period_end, now=now)
            out.append(f"{tag}: renewed, invoice {inv.number}")
        else:
            out.append(f"{tag}: renewed (no charge)")
    overdue = overdue_invoices(sub, now)
    oldest = overdue.order_by("due_at").first()
    if oldest is not None:
        days_overdue = (now - oldest.due_at).days
        if sub.status == S.ACTIVE:
            transition(sub, "mark_past_due", reason=f"invoice {oldest.number} overdue", now=now)
            out.append(f"{tag}: past due")
        if sub.status == S.PAST_DUE and days_overdue >= _cfg("PAST_DUE_TO_GRACE_DAYS"):
            transition(sub, "enter_grace", reason=f"invoice {oldest.number} {days_overdue} days overdue", now=now)
            out.append(f"{tag}: grace period")
        if sub.status == S.GRACE and sub.grace_ends_at and sub.grace_ends_at <= now:
            transition(sub, "suspend", reason="grace period ended", now=now)
            out.append(f"{tag}: suspended (read-only)")
    return out


# --- metrics --------------------------------------------------------------------------------------
def revenue_metrics(now=None) -> dict:
    now = now or timezone.now()
    mrr: dict[str, Decimal] = {}
    for sub in Subscription.objects.filter(status__in=[S.ACTIVE, S.PAST_DUE, S.GRACE]).select_related("plan_version"):
        price = sub.plan_version.prices.filter(currency=sub.currency, billing_period=sub.billing_period).first()
        if price:
            mrr[sub.currency] = mrr.get(sub.currency, Decimal(0)) + _monthly_equivalent(
                price.unit_amount * _quantity_for(price, sub.tenant_id), sub.billing_period
            )
    by_status = {}
    for status in S.values:
        by_status[status] = Subscription.objects.filter(status=status).count()
    soon = now + timedelta(days=30)
    expiring = (
        Subscription.objects.filter(status__in=[S.ACTIVE, S.TRIALING]).filter(current_period_end__lte=soon).count()
    )
    outstanding = (
        Invoice.objects.filter(status=Invoice.Status.ISSUED)
        .values("currency")
        .annotate(total=Sum("total"), paid=Sum("amount_paid"))
    )
    return {
        "mrr": {c: str(v.quantize(CENT)) for c, v in mrr.items()},
        "arr": {c: str((v * 12).quantize(CENT)) for c, v in mrr.items()},
        "subscriptions_by_status": by_status,
        "expiring_30d": expiring,
        "outstanding": {r["currency"]: str(r["total"] - r["paid"]) for r in outstanding},
    }
