# ADR-020: Mobile offline scope

- Status: **Accepted** (2026-12-07, DEC-027, approved by the user)
- Narrows: `docs/09-api-architecture.md` §5.7

## Decision
- **Offline capture:** attendance only.
- **Offline read caches:** timetable, own profile, announcements, published results.
- Everything else requires connectivity.
- Offline writes carry a client operation ID, are applied idempotently, and are **re-authorized at sync time** (membership, permission, edit window). Conflicts are returned per item; the server is authoritative.
- Offline stores are partitioned by tenant and wiped on sign-out or institute switch.

## Consequences
+ Limits sync-conflict risk (R-16) to one well-tested flow.
− Assignment submission and fee payment need connectivity.
