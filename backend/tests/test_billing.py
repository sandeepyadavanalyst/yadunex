"""Phase 3: subscriptions & entitlements (docs/06, FR-SUB-*)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from tests.conftest import client_for, invite
from yadunex.platform_core.billing import entitlements
from yadunex.platform_core.billing import services as billing
from yadunex.platform_core.billing.models import Invoice, Subscription
from yadunex.platform_core.tenancy.models import Institute

pytestmark = pytest.mark.django_db


def platform(world):
    return client_for(world.root, amr=("pwd", "otp"))


def override(world, institute, feature, value):
    r = platform(world).post(
        f"/platform/v1/institutes/{institute.id}/overrides",
        {"feature_code": feature, "value": value, "reason": "test"},
        format="json",
    )
    assert r.status_code == 201, r.data
    return r.data["id"]


def sub_of(institute) -> Subscription:
    return entitlements.live_subscription(institute.id)


# --- entitlements ------------------------------------------------------------------------------
@pytest.mark.req("FR-SUB-003")
def test_module_entitlement_is_separate_from_rbac(world):
    """The Institute Admin holds every permission, yet cannot use a module outside the plan."""
    admin = client_for(world.a_admin, institute_id=world.a.id)  # professional: no enterprise modules
    r = admin.post("/api/v1/modules/placement:enable", {"with_dependencies": True}, format="json")
    assert r.status_code == 403 and r.data["code"] == "MODULE_NOT_ENTITLED"
    oid = override(world, world.a, "module:placement", True)
    assert admin.post("/api/v1/modules/placement:enable", {"with_dependencies": True}, format="json").status_code == 200
    # Entitlement removed → module unusable, but its enablement (and data) is preserved
    platform(world).post(f"/platform/v1/institutes/{world.a.id}/overrides/{oid}:revoke")
    mods = {m["code"]: m for m in admin.get("/api/v1/modules").data["data"]}
    assert mods["placement"]["enabled"] is False and mods["placement"]["entitled"] is False
    from yadunex.platform_core.common.context import tenant_context
    from yadunex.platform_core.modules.models import TenantModule

    with tenant_context(world.a.id):
        assert TenantModule.objects.get(module_code="placement").status == "enabled"
    override(world, world.a, "module:placement", True)
    assert {m["code"]: m["enabled"] for m in admin.get("/api/v1/modules").data["data"]}["placement"] is True


@pytest.mark.req("FR-SUB-004")
def test_campus_limit_blocks_creation_with_clear_error(world):
    override(world, world.a, "limit:max_campuses", 2)  # A already has 2
    admin = client_for(world.a_admin, institute_id=world.a.id)
    r = admin.post("/api/v1/campuses", {"code": "A3", "name": "Third"}, format="json")
    assert r.status_code == 409 and r.data["code"] == "ENTITLEMENT_LIMIT_REACHED"
    assert r.data["meta"] == {"feature": "limit:max_campuses", "limit": 2, "current": 2}
    # archiving frees capacity
    assert admin.post(f"/api/v1/campuses/{world.a2}:archive", {"reason": "merge"}, format="json").status_code == 200
    assert admin.post("/api/v1/campuses", {"code": "A3", "name": "Third"}, format="json").status_code == 201
    # B is unaffected by A's override
    b = client_for(world.b_admin, institute_id=world.b.id)
    assert b.post("/api/v1/campuses", {"code": "B2", "name": "B2"}, format="json").status_code == 201


def test_member_type_limits(world):
    override(world, world.a, "limit:max_students", 0)
    admin = client_for(world.a_admin, institute_id=world.a.id)
    r = admin.post(
        "/api/v1/iam/members", {"email": "s@alpha.test", "first_name": "S", "member_type": "student"}, format="json"
    )
    assert r.status_code == 409 and r.data["meta"]["feature"] == "limit:max_students"
    assert (
        admin.post(
            "/api/v1/iam/members", {"email": "t@alpha.test", "first_name": "T", "member_type": "faculty"}, format="json"
        ).status_code
        == 201
    )


def test_metered_email_allowance(world):
    used = entitlements.metered_usage(world.a.id).get("metered:email_messages", 0)
    override(world, world.a, "metered:email_messages", used + 1)
    admin = client_for(world.a_admin, institute_id=world.a.id)
    assert (
        admin.post(
            "/api/v1/iam/members", {"email": "x1@alpha.test", "first_name": "X", "member_type": "staff"}, format="json"
        ).status_code
        == 201
    )
    r = admin.post(
        "/api/v1/iam/members", {"email": "x2@alpha.test", "first_name": "X", "member_type": "staff"}, format="json"
    )
    assert r.status_code == 402 and r.data["code"] == "QUOTA_EXHAUSTED"


def test_per_tenant_api_rate_limit(world):
    override(world, world.a, "rate:api_requests_per_min", 3)
    admin = client_for(world.a_admin, institute_id=world.a.id)
    codes = [admin.get("/api/v1/campuses").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    assert client_for(world.b_admin, institute_id=world.b.id).get("/api/v1/campuses").status_code == 200


# --- lifecycle -----------------------------------------------------------------------------------
@pytest.mark.req("FR-SUB-002")
def test_trial_expiry_then_purchase(world, django_capture_on_commit_callbacks):
    c = platform(world)
    with django_capture_on_commit_callbacks(execute=True):
        r = c.post(
            "/platform/v1/institutes",
            {
                "slug": "trialco",
                "legal_name": "T",
                "display_name": "Trial Co",
                "institute_type": "coaching",
                "campuses": [{"code": "HQ", "name": "HQ"}],
                "admin": {"email": "o@trial.test", "first_name": "O"},
            },
            format="json",
        )
    inst = Institute.objects.get(id=r.data["id"])
    assert inst.status == "trialing" and sub_of(inst).trial_ends_at is not None
    later = timezone.now() + timedelta(days=31)
    assert any("trial expired" in line for line in billing.run_cycle(now=later))
    inst.refresh_from_db()
    assert inst.status == "suspended" and inst.read_only
    assert billing.run_cycle(now=later) == []  # idempotent
    r = c.post(f"/platform/v1/institutes/{inst.id}/subscription:change-plan", {"plan_code": "basic"}, format="json")
    assert r.status_code == 200 and r.data["effective"] == "now" and r.data["invoice"]
    inst.refresh_from_db()
    assert inst.status == "active"
    assert sub_of(inst).status == "active"


@pytest.mark.req("FR-SUB-007")
def test_dunning_to_read_only_and_recovery_on_payment(world):
    sub = sub_of(world.a)
    first = Invoice.objects.get(subscription=sub)  # issued at onboarding (paid plan)
    assert first.lines.get().kind == "plan" and first.total == Decimal("399.00")
    billing.record_payment(first, amount=first.total, method="bank_transfer", reference="UTR100")

    log = billing.run_cycle(now=sub.current_period_end + timedelta(minutes=1))
    assert any("renewed, invoice" in line for line in log)
    invoice = Invoice.objects.get(subscription=sub, status="issued")
    assert invoice.total == Decimal("399.00")

    billing.run_cycle(now=invoice.due_at + timedelta(days=1))
    assert sub_of(world.a).status == "past_due"
    world.a.refresh_from_db()
    assert world.a.status == "active"  # still fully usable while past due
    billing.run_cycle(now=invoice.due_at + timedelta(days=8))
    assert sub_of(world.a).status == "grace"
    billing.run_cycle(now=invoice.due_at + timedelta(days=8 + 16))
    assert sub_of(world.a).status == "suspended"
    world.a.refresh_from_db()
    assert world.a.read_only

    tenant = client_for(world.a_admin, institute_id=world.a.id)
    assert tenant.get("/api/v1/campuses").status_code == 200
    assert tenant.post("/api/v1/campuses", {"code": "Z", "name": "Z"}, format="json").status_code == 403
    assert tenant.get("/api/v1/billing/subscription").data["subscription"]["status"] == "suspended"
    assert (
        tenant.post(
            "/api/v1/billing/plan-change-requests", {"plan_code": "standard", "note": "cheaper"}, format="json"
        ).status_code
        == 201
    )  # allowed while read-only

    c = platform(world)
    assert c.post(f"/platform/v1/institutes/{world.a.id}:activate", {"reason": "x"}, format="json").status_code == 409
    r = c.post(
        f"/platform/v1/billing/invoices/{invoice.id}:record-payment",
        {"amount": "399.00", "method": "bank_transfer", "reference": "UTR123"},
        format="json",
    )
    assert r.status_code == 200 and r.data["status"] == "paid"
    assert sub_of(world.a).status == "active"
    world.a.refresh_from_db()
    assert world.a.status == "active" and not world.a.read_only


def test_payment_reactivates_only_when_nothing_else_is_overdue(world):
    sub = sub_of(world.a)
    first = Invoice.objects.get(subscription=sub)
    billing.run_cycle(now=sub.current_period_end + timedelta(minutes=1))
    renewal = Invoice.objects.filter(subscription=sub).exclude(id=first.id).get()
    later = renewal.due_at + timedelta(days=30)
    billing.run_cycle(now=later)
    assert sub_of(world.a).status == "suspended"
    billing.record_payment(renewal, amount=renewal.total, method="upi", reference="R-1", now=later)
    assert sub_of(world.a).status == "suspended"  # onboarding invoice still overdue
    billing.record_payment(first, amount=first.total, method="upi", reference="R-2", now=later)
    assert sub_of(world.a).status == "active"


def test_manual_hold_survives_subscription_changes(world):
    c = platform(world)
    c.post(f"/platform/v1/institutes/{world.a.id}:suspend", {"reason": "abuse investigation"}, format="json")
    sub = sub_of(world.a)
    billing.run_cycle(now=sub.current_period_end + timedelta(minutes=1))  # renewal syncs status
    world.a.refresh_from_db()
    assert world.a.status == "suspended" and world.a.status_hold == "suspended"
    c.post(f"/platform/v1/institutes/{world.a.id}:activate", {"reason": "cleared"}, format="json")
    world.a.refresh_from_db()
    assert world.a.status == "active" and world.a.status_hold == ""


def test_upgrade_is_prorated_and_downgrade_is_scheduled(world):
    c = platform(world)
    sub = sub_of(world.a)  # professional monthly 399
    mid = sub.current_period_start + (sub.current_period_end - sub.current_period_start) / 2
    result = billing.change_plan(sub, "enterprise", now=mid)  # 999
    assert result["effective"] == "now"
    inv = Invoice.objects.get(number=result["invoice"])
    assert inv.lines.get().kind == "proration"
    assert abs(inv.total - Decimal("300.00")) <= Decimal("0.50")  # (999-399) × ~50%
    assert entitlements.value("module:placement", world.a.id) is True  # immediate

    r = c.post(f"/platform/v1/institutes/{world.a.id}/subscription:change-plan", {"plan_code": "basic"}, format="json")
    assert r.data["effective"] == "period_end"
    assert {"feature": "limit:max_campuses", "limit": 1, "current": 2} in r.data["over_limit"]
    assert entitlements.value("module:placement", world.a.id) is True  # not yet
    billing.run_cycle(now=sub_of(world.a).current_period_end + timedelta(minutes=1))
    assert sub_of(world.a).plan_version.plan.code == "basic"
    assert entitlements.value("module:placement", world.a.id) is False
    # over-limit mode: nothing deleted, but no new campuses
    admin = client_for(world.a_admin, institute_id=world.a.id)
    assert len(admin.get("/api/v1/campuses").data["data"]) == 2
    assert admin.post("/api/v1/campuses", {"code": "A3", "name": "x"}, format="json").status_code == 409


def test_cancel_at_period_end_then_reactivate_keeps_data(world):
    c = platform(world)
    assert (
        c.post(f"/platform/v1/institutes/{world.a.id}/subscription:cancel", {"reason": "closing"}, format="json").data[
            "cancel_at_period_end"
        ]
        is True
    )
    billing.run_cycle(now=sub_of(world.a).current_period_end + timedelta(minutes=1))
    assert sub_of(world.a) is None
    world.a.refresh_from_db()
    assert world.a.status == "suspended"
    r = c.post(f"/platform/v1/institutes/{world.a.id}/subscription:reactivate", {"reason": "came back"}, format="json")
    assert r.status_code == 200 and r.data["status"] == "active"
    assert len(client_for(world.a_admin, institute_id=world.a.id).get("/api/v1/campuses").data["data"]) == 2


def test_addons_extend_limits(world):
    override_limit = 2
    override(world, world.a, "limit:max_campuses", override_limit)
    # overrides win over add-ons; revoke and use a smaller plan to see the add-on effect
    c = platform(world)
    for o in c.get(f"/platform/v1/institutes/{world.a.id}/overrides").data["data"]:
        c.post(f"/platform/v1/institutes/{world.a.id}/overrides/{o['id']}:revoke")
    sub = sub_of(world.a)
    billing.change_plan(sub, "basic", now=sub.current_period_end - timedelta(seconds=1))
    billing.run_cycle(now=sub.current_period_end + timedelta(minutes=1))
    assert entitlements.value("limit:max_campuses", world.a.id) == 1
    c.post(
        f"/platform/v1/institutes/{world.a.id}/subscription:set-addon",
        {"addon_code": "extra_campus", "quantity": 2},
        format="json",
    )
    assert entitlements.value("limit:max_campuses", world.a.id) == 3


# --- plan catalog --------------------------------------------------------------------------------
def test_published_versions_are_immutable_and_subscribers_keep_their_version(world):
    c = platform(world)
    plans = {p["code"]: p for p in c.get("/platform/v1/billing/plans").data["data"]}
    v1 = plans["professional"]["versions"][0]
    assert (
        c.patch(f"/platform/v1/billing/plan-versions/{v1['id']}", {"trial_days": 3}, format="json").status_code == 409
    )
    draft = c.post("/platform/v1/billing/plans/professional/drafts").data
    assert draft["version_no"] == 2 and draft["entitlements"] == v1["entitlements"]
    r = c.patch(
        f"/platform/v1/billing/plan-versions/{draft['id']}",
        {"entitlements": {"limit:max_campuses": 20, "module:placement": True}},
        format="json",
    )
    assert r.status_code == 200
    assert (
        c.patch(
            f"/platform/v1/billing/plan-versions/{draft['id']}", {"entitlements": {"limit:bogus": 1}}, format="json"
        ).status_code
        == 422
    )
    assert c.post(f"/platform/v1/billing/plan-versions/{draft['id']}:publish").data["status"] == "published"
    # A (existing professional subscriber) is still on v1
    assert entitlements.value("limit:max_campuses", world.a.id) == 10
    assert sub_of(world.a).plan_version.version_no == 1


def test_invoice_numbers_are_sequential_and_payments_validated(world):
    sub = sub_of(world.a)
    i1 = billing.issue_invoice(sub, [{"kind": "adjustment", "description": "x", "quantity": 1, "unit_amount": "10"}])
    i2 = billing.issue_invoice(sub, [{"kind": "adjustment", "description": "y", "quantity": 1, "unit_amount": "5"}])
    n1, n2 = int(i1.number.rsplit("/", 1)[1]), int(i2.number.rsplit("/", 1)[1])
    assert n2 == n1 + 1
    c = platform(world)
    url = f"/platform/v1/billing/invoices/{i1.id}:record-payment"
    assert c.post(url, {"amount": "11.00", "method": "upi", "reference": "R1"}, format="json").status_code == 422
    assert c.post(url, {"amount": "4.00", "method": "upi", "reference": "R1"}, format="json").data["status"] == "issued"
    assert (
        c.post(url, {"amount": "6.00", "method": "upi", "reference": "R1"}, format="json").status_code == 422
    )  # duplicate reference
    assert c.post(url, {"amount": "6.00", "method": "upi", "reference": "R2"}, format="json").data["status"] == "paid"
    assert c.post(f"/platform/v1/billing/invoices/{i1.id}:void", {"reason": "x"}, format="json").status_code == 409
    assert (
        c.post(f"/platform/v1/billing/invoices/{i2.id}:void", {"reason": "duplicate"}, format="json").data["status"]
        == "void"
    )


def test_tax_lines_when_configured(world, settings):
    settings.YX_BILLING = {**settings.YX_BILLING, "TAX": {"name": "GST", "rate": "18.00"}}
    inv = billing.issue_invoice(
        sub_of(world.a), [{"kind": "plan", "description": "x", "quantity": 1, "unit_amount": "100"}]
    )
    assert (inv.subtotal, inv.tax_total, inv.total) == (Decimal("100.00"), Decimal("18.00"), Decimal("118.00"))
    assert inv.tax_details == {"name": "GST", "rate": "18.00"}


# --- APIs & isolation ----------------------------------------------------------------------------
def test_tenant_billing_view_and_invoice_isolation(world):
    a_inv = billing.issue_invoice(
        sub_of(world.a), [{"kind": "plan", "description": "A", "quantity": 1, "unit_amount": "1"}]
    )
    b_inv = billing.issue_invoice(
        sub_of(world.b), [{"kind": "plan", "description": "B", "quantity": 1, "unit_amount": "1"}]
    )
    a = client_for(world.a_admin, institute_id=world.a.id)
    view = a.get("/api/v1/billing/subscription").data
    assert view["subscription"]["plan"]["code"] == "professional"
    usage = {u["feature"]: u for u in view["usage"]}
    assert usage["limit:max_campuses"] == {**usage["limit:max_campuses"], "limit": 10, "used": 2}
    ids = {i["id"] for i in a.get("/api/v1/billing/invoices").data["data"]}
    assert str(a_inv.id) in ids and str(b_inv.id) not in ids
    assert a.get(f"/api/v1/billing/invoices/{b_inv.id}").status_code == 404
    assert a.get(f"/api/v1/billing/invoices/{a_inv.id}").data["lines"][0]["description"] == "A"


def test_tenant_billing_permissions(world):
    teacher, _ = invite(
        world.a,
        world.a_admin,
        "teach@alpha.test",
        member_type="faculty",
        role_code="faculty",
        scope_type="campus",
        scope_campus_code="A1",
    )
    c = client_for(teacher, institute_id=world.a.id)
    assert c.get("/api/v1/billing/subscription").status_code == 403
    assert c.get("/api/v1/billing/invoices").status_code == 403


def test_platform_billing_roles(db):
    from tests.conftest import make_platform_admin

    billing_staff = client_for(make_platform_admin("bill@platform.test", "billing"), amr=("pwd", "otp"))
    support = client_for(make_platform_admin("help@platform.test", "support"), amr=("pwd", "otp"))
    assert billing_staff.get("/platform/v1/billing/revenue").status_code == 200
    assert billing_staff.post("/platform/v1/billing/plans/basic/drafts").status_code == 403  # plans: super admin
    assert support.get("/platform/v1/billing/invoices").status_code == 200
    assert support.post("/platform/v1/billing/plans/basic/drafts").status_code == 403


def test_revenue_metrics(world):
    rev = platform(world).get("/platform/v1/billing/revenue").data
    assert rev["mrr"]["USD"] == "798.00"  # two professional subscriptions at 399/month
    assert rev["arr"]["USD"] == "9576.00"
    assert rev["subscriptions_by_status"]["active"] == 2


def test_me_context_billing_summary_only_for_billing_viewers(world):
    admin = client_for(world.a_admin, institute_id=world.a.id).get("/api/v1/me/context").data
    assert admin["billing"]["status"] == "active" and admin["billing"]["plan"] == "Professional"
    shared = client_for(world.shared, institute_id=world.a.id).get("/api/v1/me/context").data  # campus admin
    assert shared["billing"] is None
