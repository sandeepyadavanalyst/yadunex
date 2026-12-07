# ADR-002: Shared database, shared schema, tenant_id + PostgreSQL RLS, with a data-placement abstraction

- Status: **Accepted** (2026-12-07, DEC-003, approved by the user)
- Addendum (2026-12-07, DEC-004, approved): the data-placement abstraction is part of the design (tenant-keyed router, UUIDv7 keys, no hard-coded DB aliases in module code), but dedicated-database tooling is not built until a paying customer requires it.
- Note: the `yadunex_platform` role with `BYPASSRLS` described in `docs/03` §5.2 is not part of the accepted decision; the approval pack §7.2 recommends no BYPASSRLS role in any application path (pending DEC-009).
- Date: 2026-12-02

## Context
We need to serve hundreds or thousands of tenants cheaply, with strict isolation, and later move selected enterprise tenants to dedicated infrastructure without rewriting business logic.

## Decision
- Every tenant table has `tenant_id`. ORM managers auto-scope from a request/task-bound TenantContext and raise if the context is missing.
- PostgreSQL RLS (ENABLE + FORCE) on all tenant tables, keyed on a transaction-local GUC `app.tenant_id`. The app DB role has no BYPASSRLS and does not own tables.
- Composite `(tenant_id, id)` foreign keys prevent cross-tenant references.
- A `platform_data_placement` registry + Django DB router lets a tenant live in a dedicated DB with an identical schema.
- RLS is used for tenant isolation only. Campus and record rules are enforced in the service layer.

## Alternatives considered
| Option | Pros | Cons |
|---|---|---|
| Schema-per-tenant (django-tenants) | Strong separation | Migrations × N schemas, catalog bloat beyond ~1–2k schemas, cross-tenant analytics harder |
| Database-per-tenant | Strongest isolation | Cost and ops at scale; only justified for enterprise (supported via placement) |
| App-only filtering | Simple | One missed filter = data breach; no defence in depth |

## Consequences
+ Scales to thousands of tenants; dedicated tier available.
+ Two independent isolation layers plus FK-level guarantees.
− RLS adds a predicate to every query: mitigated by tenant-leading indexes.
− Must set the GUC per transaction (PgBouncer transaction mode compatible via `set_config(..., true)`).
