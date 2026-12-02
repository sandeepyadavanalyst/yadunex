"""Subscription & billing domain (docs/06). Platform-realm data: NOT tenant-RLS tables. Tenants only ever
read their own rows through billing services, which always filter by the server-side tenant context."""

from django.db import models
from django.db.models import Q

from yadunex.platform_core.common.models import BaseModel

BILLING_PERIODS = [("monthly", "Monthly"), ("quarterly", "Quarterly"), ("annual", "Annual")]
PERIOD_MONTHS = {"monthly": 1, "quarterly": 3, "annual": 12}


class Plan(BaseModel):
    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=128)
    description = models.TextField(blank=True)
    visibility = models.CharField(max_length=16, default="public")  # public | private
    sort_order = models.PositiveSmallIntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "billing_plan"

    def __str__(self):
        return self.code


class PlanVersion(BaseModel):
    """Immutable once published. Subscribers stay on their version until explicitly migrated (ADR-006)."""

    class Status(models.TextChoices):
        DRAFT = "draft"
        PUBLISHED = "published"
        RETIRED = "retired"

    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="versions")
    version_no = models.PositiveIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    trial_days = models.PositiveSmallIntegerField(default=0)
    # Caps applied on top of the entitlements while a subscription is trialing.
    trial_limits = models.JSONField(default=dict, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "billing_plan_version"
        constraints = [models.UniqueConstraint(fields=["plan", "version_no"], name="billing_plan_version_uq")]

    def __str__(self):
        return f"{self.plan.code} v{self.version_no}"


class PlanEntitlement(models.Model):
    plan_version = models.ForeignKey(PlanVersion, on_delete=models.CASCADE, related_name="entitlements")
    feature_code = models.CharField(max_length=128)
    value = models.JSONField(null=True)  # true/false, number, or null = unlimited

    class Meta:
        db_table = "billing_plan_entitlement"
        constraints = [models.UniqueConstraint(fields=["plan_version", "feature_code"], name="billing_plan_ent_uq")]

    def __str__(self):
        return f"{self.feature_code}={self.value}"


class PlanPrice(models.Model):
    class Model(models.TextChoices):
        FLAT = "flat"
        PER_CAMPUS = "per_campus"
        PER_STUDENT = "per_student"

    plan_version = models.ForeignKey(PlanVersion, on_delete=models.CASCADE, related_name="prices")
    currency = models.CharField(max_length=3)
    billing_period = models.CharField(max_length=16, choices=BILLING_PERIODS)
    pricing_model = models.CharField(max_length=16, choices=Model.choices, default=Model.FLAT)
    unit_amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "billing_plan_price"
        constraints = [
            models.UniqueConstraint(fields=["plan_version", "currency", "billing_period"], name="billing_price_uq"),
            models.CheckConstraint(condition=Q(unit_amount__gte=0), name="billing_price_nonneg_ck"),
        ]

    def __str__(self):
        return f"{self.unit_amount} {self.currency}/{self.billing_period}"


class Addon(BaseModel):
    """Purchasable increments: limits add (× quantity), booleans/modules OR (docs/06 §3)."""

    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=128)
    entitlements = models.JSONField(default=dict)  # {"limit:max_campuses": 1, "module:transport": true}
    prices = models.JSONField(
        default=list
    )  # [{"currency": "USD", "billing_period": "monthly", "unit_amount": "20.00"}]
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "billing_addon"

    def __str__(self):
        return self.code


class Subscription(BaseModel):
    class Status(models.TextChoices):
        TRIALING = "trialing"
        ACTIVE = "active"
        PAST_DUE = "past_due"
        GRACE = "grace"
        SUSPENDED = "suspended"
        CANCELLED = "cancelled"
        EXPIRED = "expired"

    LIVE = ("trialing", "active", "past_due", "grace", "suspended", "expired")

    tenant = models.ForeignKey("tenancy.Institute", on_delete=models.PROTECT, related_name="subscriptions")
    plan_version = models.ForeignKey(PlanVersion, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=16, choices=Status.choices)
    billing_period = models.CharField(max_length=16, choices=BILLING_PERIODS, default="monthly")
    currency = models.CharField(max_length=3, default="USD")
    current_period_start = models.DateTimeField()
    current_period_end = models.DateTimeField()
    trial_ends_at = models.DateTimeField(null=True, blank=True)
    grace_ends_at = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    scheduled_plan_version = models.ForeignKey(
        PlanVersion, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    auto_renew = models.BooleanField(default=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "billing_subscription"
        constraints = [
            # One live subscription per tenant (cancelled ones are history).
            models.UniqueConstraint(
                fields=["tenant"], condition=~Q(status="cancelled"), name="billing_one_live_subscription_uq"
            ),
        ]

    def __str__(self):
        return f"{self.tenant_id}:{self.status}"


class SubscriptionAddon(models.Model):
    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name="addons")
    addon = models.ForeignKey(Addon, on_delete=models.PROTECT, related_name="+")
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "billing_subscription_addon"
        constraints = [models.UniqueConstraint(fields=["subscription", "addon"], name="billing_sub_addon_uq")]

    def __str__(self):
        return f"{self.addon_id}×{self.quantity}"


class SubscriptionEvent(BaseModel):
    """Append-only lifecycle history."""

    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name="events")
    event = models.CharField(max_length=32)
    from_status = models.CharField(max_length=16, blank=True)
    to_status = models.CharField(max_length=16, blank=True)
    detail = models.JSONField(default=dict)
    reason = models.TextField(blank=True)
    actor_user_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "billing_subscription_event"

    def __str__(self):
        return self.event


class EntitlementOverride(BaseModel):
    """Per-tenant deal terms set by platform staff (custom enterprise, goodwill)."""

    tenant = models.ForeignKey("tenancy.Institute", on_delete=models.CASCADE, related_name="+")
    feature_code = models.CharField(max_length=128)
    value = models.JSONField(null=True)
    reason = models.TextField()
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_by_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "billing_entitlement_override"
        constraints = [models.CheckConstraint(condition=~Q(reason=""), name="billing_override_reason_ck")]

    def __str__(self):
        return f"{self.feature_code}={self.value}"


class UsageCounter(models.Model):
    """Monthly metered usage (period_key = YYYY-MM)."""

    tenant = models.ForeignKey("tenancy.Institute", on_delete=models.CASCADE, related_name="+")
    feature_code = models.CharField(max_length=128)
    period_key = models.CharField(max_length=16)
    value = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "billing_usage_counter"
        constraints = [
            models.UniqueConstraint(fields=["tenant", "feature_code", "period_key"], name="billing_usage_uq")
        ]

    def __str__(self):
        return f"{self.feature_code}@{self.period_key}={self.value}"


class InvoiceSequence(models.Model):
    """Gap-free invoice numbering per issuer and fiscal year (row-locked)."""

    issuer = models.CharField(max_length=16)
    fiscal_year = models.CharField(max_length=9)
    next_value = models.PositiveBigIntegerField(default=1)

    class Meta:
        db_table = "billing_invoice_sequence"
        constraints = [models.UniqueConstraint(fields=["issuer", "fiscal_year"], name="billing_invoice_seq_uq")]

    def __str__(self):
        return f"{self.issuer}/{self.fiscal_year}"


class Invoice(BaseModel):
    """SaaS invoice to a tenant. Immutable once issued; corrections void and re-issue (ADR-009)."""

    class Status(models.TextChoices):
        ISSUED = "issued"
        PAID = "paid"
        VOID = "void"

    tenant = models.ForeignKey("tenancy.Institute", on_delete=models.PROTECT, related_name="+")
    subscription = models.ForeignKey(Subscription, on_delete=models.PROTECT, related_name="invoices")
    number = models.CharField(max_length=32, unique=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.ISSUED)
    currency = models.CharField(max_length=3)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    tax_total = models.DecimalField(max_digits=14, decimal_places=2)
    total = models.DecimalField(max_digits=14, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_details = models.JSONField(default=dict)
    period_start = models.DateTimeField(null=True, blank=True)
    period_end = models.DateTimeField(null=True, blank=True)
    issued_at = models.DateTimeField()
    due_at = models.DateTimeField()
    paid_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(blank=True)

    class Meta:
        db_table = "billing_invoice"
        constraints = [
            models.CheckConstraint(
                condition=Q(total=models.F("subtotal") + models.F("tax_total")), name="billing_invoice_total_ck"
            ),
            models.CheckConstraint(
                condition=Q(amount_paid__gte=0) & Q(amount_paid__lte=models.F("total")), name="billing_invoice_paid_ck"
            ),
        ]

    def __str__(self):
        return self.number

    @property
    def balance(self):
        return self.total - self.amount_paid


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    kind = models.CharField(max_length=16)  # plan | addon | proration | adjustment
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=12, decimal_places=4, default=1)
    unit_amount = models.DecimalField(max_digits=14, decimal_places=2)
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "billing_invoice_line"

    def __str__(self):
        return self.description


class Payment(BaseModel):
    class Method(models.TextChoices):
        BANK_TRANSFER = "bank_transfer"
        CHEQUE = "cheque"
        CASH = "cash"
        CARD = "card"
        UPI = "upi"
        GATEWAY = "gateway"

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    method = models.CharField(max_length=16, choices=Method.choices)
    reference = models.CharField(max_length=128)
    received_at = models.DateTimeField()
    recorded_by_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "billing_payment"
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="billing_payment_positive_ck"),
            models.UniqueConstraint(fields=["method", "reference"], name="billing_payment_reference_uq"),
        ]

    def __str__(self):
        return f"{self.amount} {self.method}"


class PlanChangeRequest(BaseModel):
    """A tenant asking to change plan; actioned by platform billing staff."""

    tenant = models.ForeignKey("tenancy.Institute", on_delete=models.CASCADE, related_name="+")
    requested_plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="+")
    note = models.TextField(blank=True)
    requested_by_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=16, default="open")  # open | done | declined
    resolved_by_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "billing_plan_change_request"

    def __str__(self):
        return f"{self.tenant_id}->{self.requested_plan_id}"
