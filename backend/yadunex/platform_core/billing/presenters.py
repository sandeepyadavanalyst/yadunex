"""JSON shapes shared by the platform and tenant billing APIs."""

from .models import Invoice, PlanVersion, Subscription


def plan_version_payload(v: PlanVersion) -> dict:
    return {
        "id": str(v.id),
        "plan": v.plan.code,
        "version_no": v.version_no,
        "status": v.status,
        "trial_days": v.trial_days,
        "trial_limits": v.trial_limits,
        "published_at": v.published_at,
        "entitlements": {e.feature_code: e.value for e in v.entitlements.all()},
        "prices": [
            {
                "currency": p.currency,
                "billing_period": p.billing_period,
                "pricing_model": p.pricing_model,
                "unit_amount": str(p.unit_amount),
            }
            for p in v.prices.all()
        ],
    }


def subscription_payload(sub: Subscription | None) -> dict | None:
    if sub is None:
        return None
    price = sub.plan_version.prices.filter(currency=sub.currency, billing_period=sub.billing_period).first()
    return {
        "id": str(sub.id),
        "status": sub.status,
        "plan": {
            "code": sub.plan_version.plan.code,
            "name": sub.plan_version.plan.name,
            "version": sub.plan_version.version_no,
        },
        "scheduled_plan": (
            {"code": sub.scheduled_plan_version.plan.code, "name": sub.scheduled_plan_version.plan.name}
            if sub.scheduled_plan_version_id
            else None
        ),
        "billing_period": sub.billing_period,
        "currency": sub.currency,
        "price": str(price.unit_amount) if price else None,
        "current_period_start": sub.current_period_start,
        "current_period_end": sub.current_period_end,
        "trial_ends_at": sub.trial_ends_at,
        "grace_ends_at": sub.grace_ends_at,
        "cancel_at_period_end": sub.cancel_at_period_end,
        "addons": [
            {"code": a.addon.code, "name": a.addon.name, "quantity": a.quantity}
            for a in sub.addons.select_related("addon")
        ],
    }


def invoice_payload(inv: Invoice, *, lines: bool = False) -> dict:
    out = {
        "id": str(inv.id),
        "number": inv.number,
        "tenant_id": str(inv.tenant_id),
        "status": inv.status,
        "currency": inv.currency,
        "subtotal": str(inv.subtotal),
        "tax_total": str(inv.tax_total),
        "total": str(inv.total),
        "amount_paid": str(inv.amount_paid),
        "balance": str(inv.balance),
        "issued_at": inv.issued_at,
        "due_at": inv.due_at,
        "paid_at": inv.paid_at,
        "period_start": inv.period_start,
        "period_end": inv.period_end,
        "tax_details": inv.tax_details,
        "void_reason": inv.void_reason,
    }
    if lines:
        out["lines"] = [
            {
                "kind": line.kind,
                "description": line.description,
                "quantity": str(line.quantity),
                "unit_amount": str(line.unit_amount),
                "amount": str(line.amount),
            }
            for line in inv.lines.all()
        ]
        out["payments"] = [
            {"amount": str(p.amount), "method": p.method, "reference": p.reference, "received_at": p.received_at}
            for p in inv.payments.all()
        ]
    return out
