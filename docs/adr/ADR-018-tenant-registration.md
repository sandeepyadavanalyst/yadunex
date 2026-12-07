# ADR-018: Tenant registration, platform approval and provisioning

- Status: **Accepted** (2026-12-07, DEC-025, approved by the user)
- Detail: `docs/architecture/architecture-approval-pack.md` §11.1–§11.2

## Decision
1. **Self-service:** public registration form → email and phone verification (OTP) → `tenant_registration` record → platform review (legitimacy, duplicate check) by authorised platform roles → approve, or reject with a recorded reason.
2. **Sales-led:** authorised platform staff may create a tenant directly; it follows the same provisioning saga.
3. **Provisioning** is an idempotent saga: create tenant (`provisioning`) and trial subscription → clone role templates (ADR-012) → apply the chosen academic template (ADR-013) → create head branch → enable entitled modules → seed configuration → invite the Institute Owner → tenant `trialing`. Each step records completion; retries resume.
4. No tenant data exists before approval; rejected registrations hold only the registration record (retention per privacy policy).
5. Public endpoints are rate-limited and protected against automated abuse.

## Consequences
+ Onboarding without engineering involvement (AC-F-01).
− Requires a registration review queue in the platform console and OTP delivery (DEC-019).
