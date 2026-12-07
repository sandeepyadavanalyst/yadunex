# ADR-011: No automatic deletion of tenant records on subscription expiry or cancellation

- Status: **Accepted** (2026-12-07, DEC-013, approved by the user)
- Date: 2026-12-07
- Supersedes: `docs/06-subscription-entitlement-architecture.md` §3 (expired/cancelled login window) and §5 (`cancelled → archived → crypto-shred/delete`); `docs/08-data-dictionary.md` §5 row "Tenant data after cancellation"

## Context
`CLAUDE.md` §6 states that subscription expiry must never automatically delete academic or financial records. The earlier design archived and crypto-shredded tenant data automatically after a retention window following cancellation.

## Decision
1. Subscription expiry, non-payment or cancellation **never deletes** academic or financial records.
2. Lifecycle: grace → suspended (**read-only**) → closed. In `closed`, the Institute Owner can still log in to export data and settle billing.
3. Deletion happens **only** when the Institute Owner submits a verified offboarding request, after a full export has been offered, and only for data classes whose statutory retention period has ended. Records that must be retained stay in restricted, read-only archival.
4. Every deletion produces a certificate of deletion and an audit entry.
5. No scheduled job may delete tenant business data based on subscription state.

## Open sub-questions
- Can guardians view results and pay outstanding fees while the tenant is read-only?
- Retention periods per record class require legal review (DEC-023).

## Consequences
+ Meets `CLAUDE.md` §6; protects institutes and students from data loss due to billing events.
− Storage for closed tenants continues to cost money; to be priced or tiered (cold storage).
− Requires a verified offboarding workflow and retention engine tests (no deletion triggered by subscription transitions).
