# ADR-019: Organization (multi-institute group) layer deferred

- Status: **Accepted** (2026-12-07, DEC-026, approved by the user)
- Defers: `docs/03` §3–§4 Organization concept; `docs/02` FR-TEN-004

## Decision
Each institute is its own tenant. No organization entity, group-level users or consolidated group reporting in the MVP. A person working for several institutes of one trust holds a membership in each (ADR-004).

## Consequences
+ Simpler model; no cross-tenant aggregation path to secure.
− Trusts running several institutes must use institute switching; consolidated reporting is a later feature requiring its own decision and isolation design.
