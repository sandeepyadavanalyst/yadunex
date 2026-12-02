# ADR-006: Entitlements separate from RBAC; immutable plan versions

- Status: Proposed
- Date: 2026-12-02

## Decision
Plans are versioned and immutable once published. Subscriptions point to a plan version. Entitlement resolution = override > plan version + add-ons > defaults, materialized per tenant into a snapshot and cache. Guards: `ModuleEntitled`, `require_feature`, `quota.consume`. RBAC never references plans; entitlements never reference users.

## Consequences
+ Price and plan changes never silently alter existing customers' contracts.
+ Clear errors (`MODULE_NOT_ENTITLED` vs `PERMISSION_DENIED`) for support and UX.
