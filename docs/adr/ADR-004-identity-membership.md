# ADR-004: Global identity + per-tenant membership and profile

- Status: **Accepted** (2026-12-07, DEC-005, approved by the user)
- Date: 2026-12-02

## Context
One person can be a guardian in one institute and faculty in another. Unrelated institutes must never see each other's personal data.

## Decision
`identity_user` (global) holds only login credentials and authentication factors. `tenancy_membership` links a user to an institute. `tenancy_person_profile` (tenant-owned, RLS) holds all personal data as known to that institute. Tenant admins cannot enumerate global identities. Invitations are matched by email/phone and need acceptance by the person. Students may have a profile without a login (young children).

## Consequences
+ Single sign-in across institutes, no PII leakage between tenants.
− Profile data may be duplicated across institutes for the same person. This is accepted, and it is privacy-correct.
