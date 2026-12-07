# YADUNEX — Subscription & Entitlement Architecture (Deliverable #9)

## 1. Principle
> **The subscription decides what the institute can access. RBAC decides what a user can do within that.**

These are two independent engines with one combined guard:

```
allowed = Entitlements.allows(tenant, feature/module, quantity?)  AND  RBAC.allows(member, permission, scope)
```

Entitlements never reference users or roles. RBAC never references plans.

## 2. Domain model

```mermaid
erDiagram
    PLAN ||--o{ PLAN_VERSION : "has versions"
    PLAN_VERSION ||--o{ PLAN_ENTITLEMENT : grants
    PLAN_VERSION ||--o{ PLAN_PRICE : "priced as"
    FEATURE ||--o{ PLAN_ENTITLEMENT : "is granted by"
    MODULE ||--o{ FEATURE : contains
    ADDON ||--o{ ADDON_ENTITLEMENT : grants
    INSTITUTE ||--o{ SUBSCRIPTION : holds
    SUBSCRIPTION }o--|| PLAN_VERSION : "is on"
    SUBSCRIPTION ||--o{ SUBSCRIPTION_ADDON : includes
    SUBSCRIPTION ||--o{ SUBSCRIPTION_EVENT : "history"
    INSTITUTE ||--o{ ENTITLEMENT_OVERRIDE : "custom deals"
    INSTITUTE ||--|| TENANT_ENTITLEMENT_SNAPSHOT : "resolved"
    INSTITUTE ||--o{ USAGE_COUNTER : meters
    SUBSCRIPTION ||--o{ PLATFORM_INVOICE : bills
    PLATFORM_INVOICE ||--o{ PLATFORM_PAYMENT : "paid by"
```

| Entity | Purpose |
|---|---|
| `platform_module` | Catalog of modules (from manifests): code, name, tier, depends_on |
| `platform_feature` | Feature flags and limits. `kind ∈ {module, boolean, limit, metered}`. Examples: `module:lms`, `attendance.qr_marking`, `limit:max_campuses`, `metered:sms_messages` |
| `plan` | Commercial plan identity (code, name, public/private, segment) |
| `plan_version` | Immutable snapshot of the plan's entitlements and prices. Publishing a change creates a new version. Existing subscribers stay on their version until migrated. |
| `plan_entitlement` | (plan_version, feature, value). Value is `true`, a number, or `null` for unlimited |
| `plan_price` | (plan_version, currency, billing_period, pricing_model, unit_amount, tiers JSON) |
| `addon` / `addon_entitlement` | Purchasable increments (+1 campus, +10 GB, Transport module, SMS pack) |
| `subscription` | Tenant's contract: plan_version, status, period dates, trial end, grace end, billing period, currency, auto-renew, contract term |
| `subscription_addon` | Add-ons with quantity |
| `entitlement_override` | Super Admin per-tenant overrides (value, reason, expiry). Used for custom enterprise deals and goodwill. |
| `tenant_entitlement_snapshot` | Materialized resolution (JSON) + `version` hash. Cached in Redis. Rebuilt on any input change. |
| `usage_counter` | (tenant, feature, period) current value, plus `usage_event` for metered items |
| `platform_invoice`, `platform_invoice_line`, `platform_payment` | Billing documents for the SaaS subscription. These are separate from the tenant's own fee invoices. |

## 3. Resolution

```
effective(feature) =
    override(feature)                  if an active override exists
  else max/OR( plan_version.value(feature), Σ addons.value(feature) for limits / OR for booleans )
  else platform_default(feature)       (normally: false / 0)
```

- Limits are additive with add-ons (`max_campuses = plan 3 + addon 2 = 5`). `null` means unlimited.
- Status modifiers are applied after resolution:
  - `trialing`: plan entitlements, with trial caps from `plan_version.trial_limits` (for example max 200 students).
  - `past_due` / `grace`: full entitlements plus banners.
  - `suspended`: **read-only mode**. All modules view/export only. Billing and data export are allowed.
  - `cancelled` (post-period) / `expired`: login is limited to the Institute Admin for export and billing for the retention window, then archived.

> **SUPERSEDED (2026-12-07) by DEC-013 / ADR-011.** Expiry or cancellation never deletes academic or financial records. The tenant becomes read-only, then closed; the **Institute Owner** keeps login for export and billing with no time limit. See `docs/architecture/architecture-approval-pack.md` §11.

## 4. Default plan catalog (seed data, all editable)

| Feature | Free Trial | Basic | Standard | Professional | Enterprise | Custom Ent. |
|---|---|---|---|---|---|---|
| Trial days | 30 | – | – | – | – | negotiable |
| max_campuses | 1 | 1 | 3 | 10 | unlimited | contract |
| max_students | 200 | 500 | 2,500 | 10,000 | unlimited | contract |
| max_faculty | 30 | 50 | 250 | 1,000 | unlimited | contract |
| max_users (all) | 500 | 1,500 | 8,000 | 35,000 | unlimited | contract |
| storage_gb | 2 | 10 | 50 | 250 | 1,000 | contract |
| api_requests_per_min (tenant) | 300 | 600 | 1,500 | 5,000 | 15,000 | contract |
| sms_messages / month | 100 | 1,000 | 5,000 | 20,000 | 100,000 | contract |
| email_messages / month | 2,000 | 10,000 | 50,000 | 250,000 | 1M | contract |
| Core modules (#1–8, 11, 14, 23, 24, 31-basic) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Standard modules (9, 10, 12, 13, 15, 16, 18, 25) | ✓ | – | ✓ | ✓ | ✓ | ✓ |
| Professional modules (17, 19–22, 26, 27, 30, 31-advanced) | ✓ (limited) | – | add-on | ✓ | ✓ | ✓ |
| Enterprise modules (28, 29) | – | – | – | add-on | ✓ | ✓ |
| Custom domain | – | – | ✓ | ✓ | ✓ | ✓ |
| SSO (SAML/OIDC) | – | – | – | – | ✓ | ✓ |
| Dedicated database | – | – | – | – | add-on | ✓ |
| Public API & webhooks | – | – | – | ✓ | ✓ | ✓ |
| Audit retention (years) | 1 | 2 | 3 | 5 | 7 | contract |
| Support level | community | email | email+chat | priority | dedicated CSM | SLA contract |

## 5. Lifecycle state machine

```mermaid
stateDiagram-v2
    [*] --> pending_approval: self-registration
    [*] --> trialing: admin-created trial
    pending_approval --> trialing: approved
    pending_approval --> rejected: rejected
    trialing --> active: payment / activation
    trialing --> expired: trial ended, no conversion
    active --> active: renewal paid / upgrade (immediate, prorated)
    active --> pending_downgrade: downgrade requested
    pending_downgrade --> active: period end → new plan_version applied
    active --> past_due: invoice unpaid at due date
    past_due --> active: paid
    past_due --> grace: after N days (config, default 7)
    grace --> active: paid
    grace --> suspended: grace ended (default 15 days)
    suspended --> active: paid / reactivated by admin
    active --> cancelled: cancel (effective period end)
    suspended --> cancelled: cancel or after M days
    expired --> active: purchase
    cancelled --> archived: retention period elapsed (export offered, then crypto-shred/delete)
    rejected --> [*]
    archived --> [*]
```

> **SUPERSEDED (2026-12-07) by DEC-013 / ADR-011.** The `cancelled → archived → crypto-shred/delete` transition is withdrawn. Deletion only on a verified offboarding request by the Institute Owner, after export, for data whose statutory retention has ended. The revised state machines are in `docs/architecture/architecture-approval-pack.md` §11.2–§11.3.

All transitions are executed by `SubscriptionService.transition(event)`. Each one writes a `subscription_event` row, emits a domain event (`SubscriptionStatusChanged`), rebuilds the entitlement snapshot and sends notifications (dunning emails at T-14, T-7, T-1, T+1, T+7 and so on, all configurable).

### 5.1 Upgrade / downgrade rules
- **Upgrade:** immediate. A prorated charge is computed for the remainder of the period. Entitlements apply instantly.
- **Downgrade:** scheduled at period end by default. Pre-check: if current usage exceeds the new limits (for example 5 campuses vs a limit of 3), the downgrade is allowed but the tenant enters **over-limit mode**: no new records of that type until usage is within the limit. Nothing is deleted or auto-deactivated.
- **Module removal on downgrade:** the module goes to `entitlement_suspended` (read-only window, then hidden). Data is preserved.

## 6. Enforcement points

| Point | Mechanism | Error |
|---|---|---|
| API module access | DRF permission class `ModuleEntitled(module_code)` on every viewset (declared in a base viewset via `module = "fees"`) | 403 `MODULE_NOT_ENTITLED` |
| Feature flags | `@require_feature("attendance.qr_marking")` on services/endpoints | 403 `FEATURE_NOT_ENTITLED` |
| Hard limits | `quota.consume("limit:max_students", +1)` inside the creating service's transaction. It uses `SELECT … FOR UPDATE` on the tenant's usage row (or an advisory lock) to avoid race-overshoot. | 409 `ENTITLEMENT_LIMIT_REACHED` |
| Metered usage | `usage.record("metered:sms_messages", n)`. Pre-check for sufficient balance. Over-limit behaviour is per feature: block, or allow and bill overage. | 402 `QUOTA_EXHAUSTED` |
| API rate | Redis token bucket keyed `t:{tid}:rl`, limit from the snapshot | 429 |
| Storage | Presign upload checks `storage_used + size ≤ quota`. A nightly reconciliation job recalculates from object-storage inventory. | 413 `STORAGE_QUOTA_EXCEEDED` |
| UI | `GET /api/v1/me/context` returns entitlements + permissions + enabled modules, so the UI can show upgrade prompts | — |

## 7. Billing (SaaS invoices)
- Invoice numbers are gap-free per issuing entity per fiscal year (numbering service).
- Lines: plan, add-ons, prorations, overages, discounts, taxes. Taxes come from a `TaxProvider` interface with jurisdiction plug-ins, for example GST (India), VAT (EU/UK) and US sales tax via an external provider.
- Payments: a `PaymentGateway` adapter (shared with the tenant fee module, but with **platform** merchant credentials), plus manual payment recording (bank transfer/cheque) with proof upload and Super Admin verification.
- Credit notes for refunds and corrections. Invoices are immutable once issued.
- Revenue metrics (MRR, ARR, churn, expansion) are computed by a nightly job into `platform_revenue_metrics`.

## 8. Implementation notes (Phase 3)

| Topic | Implementation |
|---|---|
| Code | `backend/yadunex/platform_core/billing/` (`entitlements.py`, `services.py`, `models.py`, `seed.py`) |
| Feature codes | `module:<code>` (from the module catalog), `limit:max_campuses / max_users / max_students / max_faculty / storage_gb / audit_retention_years`, `rate:api_requests_per_min`, `metered:sms_messages / email_messages`, `feature:custom_domain / sso / public_api / dedicated_db` |
| Stock limits | Counted live inside the creating transaction under a per-tenant, per-feature advisory lock, so they cannot drift or be overshot by concurrent requests. Archived campuses and ended memberships do not count. |
| Metered usage | `billing_usage_counter` per tenant, feature and month. Invitation emails consume `metered:email_messages` today; SMS arrives with the communication module. |
| Institute status | Follows the subscription (`trialing` → trialing; `active`, `past_due`, `grace` → active; `suspended`, `expired`, `cancelled` → suspended/read-only) **unless** platform staff placed a manual hold (`status_hold`). The console's "Activate" only releases a manual hold; billing suspensions are resolved by payment or reactivation. |
| Onboarding | Creates the subscription before anything else, so campuses must fit the chosen plan (the default trial allows 1 campus). |
| Billing cycle | `manage.py run_billing_cycle` (idempotent; to be scheduled daily with Celery beat). |
| Not yet implemented | Online payment gateway (open decision D2), jurisdiction tax providers (D1; a flat-rate provider is configurable via `YX_BILLING["TAX"]`), invoice PDFs, credit notes (voiding unpaid invoices is supported), dunning emails. |
