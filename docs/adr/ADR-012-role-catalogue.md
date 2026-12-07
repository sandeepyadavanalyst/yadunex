# ADR-012: Default role catalogue (platform and institute)

- Status: **Accepted** (2026-12-07, DEC-007, approved by the user)
- Date: 2026-12-07
- Supersedes: `docs/05-rbac-permission-matrix.md` §3 (default templates) and §5 (platform roles); refines ADR-005 (mechanism unchanged)

## Context
`CLAUDE.md` §5 lists six platform roles and eleven institute roles. The earlier design had four platform roles and nine tenant templates (no Institute Owner, Branch Admin, Admission Officer or Accountant by default; an extra Inventory Manager).

## Decision
**Platform realm** (no tenant membership; `platform.*` permissions only): SaaS Super Admin, Platform Operations Admin, Subscription Manager, Billing Administrator, Support Administrator, Platform Analyst. Optional: Platform Auditor.

**Institute templates** (cloned into each tenant at provisioning; editable except system-critical permissions):

| Template | Default scope |
|---|---|
| Institute Owner | Tenant |
| Institute Admin | Tenant |
| Director | Tenant or branch |
| Branch Admin | Branch |
| Academic Coordinator | Branch / department / program |
| Admission Officer | Branch / program |
| Accountant | Tenant or branch |
| Faculty | Section / subject offering (derived from teaching assignments) |
| Examination Controller | Tenant or branch |
| Student | Self |
| Parent/Guardian | Linked students |

Optional pack: Class Teacher, Head of Department, Receptionist, Inventory Manager.

**Institute Owner rules:** holds contract, billing, ownership transfer and full data export; cannot be removed or demoted by an Institute Admin; ownership transfer requires the current Owner's confirmation, or a platform-verified process if the Owner is unavailable; the last Owner cannot be removed.

## Open sub-question
Whether a tenant may have more than one Owner.

## Consequences
+ Matches `CLAUDE.md`; clear owner accountability for contract and data export (ADR-011).
− The default permission matrix (`docs/05` §4) must be reissued for the new templates before Phase 2 remediation.
