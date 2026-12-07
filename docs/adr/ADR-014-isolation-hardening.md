# ADR-014: Tenant isolation hardening set

- Status: **Accepted** (2026-12-07, DEC-009, approved by the user)
- Date: 2026-12-07
- Builds on: ADR-002 (shared schema + RLS), ADR-004 (identity)
- Supersedes: `docs/03` §5.2 `yadunex_platform` role with `BYPASSRLS`; `docs/09` §3.1 `SameSite=Lax` + readable CSRF-token design
- Threats addressed: T-03, T-21, T-30, T-40, T-41, T-75 in `docs/security/tenant-threat-model.md`

## Decision (all required for MVP)
1. **Identity tables:** self-row RLS for the application role (`id`/`user_id = app.user_id`). Login lookup by hashed identifier goes through a narrow `SECURITY DEFINER` function returning only what login needs.
2. **No RLS bypass in application paths:** no role used by API, workers, relay or console has `BYPASSRLS`. Platform jobs needing tenant data iterate tenants and open a tenant context per tenant. Platform views read platform tables and aggregated, non-PII metrics.
3. **Support access grants:** platform staff reach tenant data only through a grant with reason, ticket reference, access level, expiry ≤ 8 hours and approver; visible and revocable by tenant admins; every action audited with `impersonator_user_id`; payments, role changes and exports blocked during support access.
4. **Web CSRF:** one design. The BFF holds tokens server-side; cookies are httpOnly, `Secure`, `SameSite=Strict`; unsafe methods require a same-origin `Origin` header and a custom request header. Mobile uses bearer tokens (CSRF not applicable).
5. **Revocation:** ending or suspending a membership revokes its sessions immediately; membership-cache invalidation target < 5 seconds (hard maximum 60 seconds).
6. **Database roles in production:** the table-owner/migration role is `NOLOGIN`; migrations run through a separate deploy identity; runtime roles are non-owners with `NOBYPASSRLS`.

## Verification
Acceptance criteria AC-ISO-6 and AC-ISO-7 in `docs/project/mvp-scope.md`; tests listed in the threat model §6.

## Consequences
+ Closes the identity-enumeration and uncontrolled-staff-access gaps found in the audit (AUD-009, AUD-010).
− Requires changes to existing code (identity migrations, a support-grant model, CSRF alignment check, DB role setup); sized in the conformance review.
