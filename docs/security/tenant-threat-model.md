# YADUNEX — Tenant Isolation and Security Threat Model

| Field | Value |
|---|---|
| Version | 1.0 (for user review) |
| Date | 2026-12-07 |
| Status | **Approved 2026-12-07** (approval pack §23 item 10). Legal points remain subject to legal review (DEC-023). |
| Method | STRIDE per trust boundary + tenant-specific abuse cases |
| Inputs | [system-context.md](../architecture/system-context.md) §5 (trust boundaries), [tenant-request-lifecycle.md](../architecture/tenant-request-lifecycle.md), `docs/03` §5 and §7 |

> This threat model describes the **proposed** architecture. Statements about existing code come from static inspection, not testing. Legal points (DPDP Act 2023) are flagged for legal review and are not legal advice.

## 1. Assets

| ID | Asset | Classification | Why it matters |
|---|---|---|---|
| AS-1 | Student and guardian personal data (names, contacts, DOB, addresses, photos) | PII, mostly **children's data** | Privacy law; reputational harm |
| AS-2 | Sensitive personal data (government IDs, health notes, caste/category where collected, bank details) | Sensitive PII | Highest harm if leaked |
| AS-3 | Academic records (enrolments, marks, results, certificates) | Academic record | Integrity and permanence; legal value |
| AS-4 | Financial records (invoices, payments, receipts, refunds) | Financial | Money, tax, fraud |
| AS-5 | Credentials and sessions (password hashes, MFA secrets, refresh tokens, reset tokens) | Secret | Account takeover |
| AS-6 | Tenant configuration and RBAC (roles, assignments, overrides) | Internal | Privilege escalation |
| AS-7 | Platform data (tenants, subscriptions, SaaS invoices) | Confidential | Commercial |
| AS-8 | Audit logs | Integrity-critical | Forensics, accountability |
| AS-9 | Secrets (DB credentials, gateway keys, webhook secrets, KMS keys) | Secret | Full compromise |
| AS-10 | Files (documents, report cards, exports) | Mixed, often sensitive | Bulk leakage |

## 2. Threat actors

| ID | Actor | Capability | Motivation |
|---|---|---|---|
| TA-1 | Malicious or curious user of Tenant A | Valid account in A | Access B's data or A's restricted data |
| TA-2 | User with memberships in A and B (e.g. teacher at two institutes, parent with children at two schools) | Valid accounts in both | Accidental or deliberate cross-use |
| TA-3 | Low-privilege insider within a tenant (student, guardian, junior staff) | Valid account | Change marks, attendance, fees; view others' data |
| TA-4 | External attacker | Internet access | Account takeover, data theft, fraud, defacement |
| TA-5 | Platform staff (support, billing, operations) | Platform console access | Curiosity, error, coercion |
| TA-6 | Compromised third party (gateway, SMS provider, dependency) | Supply chain position | Injection, data exfiltration |
| TA-7 | Former staff of an institute | Previously valid account | Revenge, data theft |

## 3. STRIDE by trust boundary

### TB-1 / TB-2: Internet → edge → application

| ID | STRIDE | Threat | Controls (proposed) | Residual |
|---|---|---|---|---|
| T-01 | Spoofing | Credential stuffing / brute force on login | Per-IP and per-account rate limits, progressive delay, lockout, breached-password check, MFA (mandatory for platform and admin roles) | Low |
| T-02 | Spoofing | Session theft via XSS | Tokens never readable by JS (BFF, httpOnly cookies), strict CSP with nonces, output encoding | Low |
| T-03 | Tampering | CSRF on cookie-authenticated web | `SameSite=Strict`, `Origin` check, mandatory custom header on unsafe methods (one design; resolves CON-006) | Low |
| T-04 | Spoofing | Refresh-token replay | Rotation with reuse detection revoking the token family | Low |
| T-05 | Elevation | Password-reset abuse (enumeration, token guessing, reset hijack) | Uniform responses, single-use hashed tokens with short expiry, rate limits, notify on reset, revoke sessions after reset | Low–Medium |
| T-06 | DoS | Abuse of public endpoints (admission form, registration, verification) | Rate limits, CAPTCHA, payload size limits, WAF, queue-based processing | Medium |
| T-07 | Info disclosure | Verbose errors / stack traces | RFC 9457 problem details only; no stack traces in production | Low |

### TB-4: Tenant A ↔ Tenant B (the mandatory boundary)

| ID | STRIDE | Threat | Controls | Residual |
|---|---|---|---|---|
| **T-10** | Elevation | **IDOR**: A's user requests B's object ID | ORM scoping + RLS + 404 on out-of-tenant IDs; isolation test for every endpoint | Low |
| **T-11** | Tampering | **Client-supplied tenant ID** in body/query/header/host | Tenant context from membership only; tenant IDs in input ignored or rejected; tested | Low |
| **T-12** | Tampering | **Cross-tenant foreign key**: A creates a record referencing B's section/student | Composite `(tenant_id, x_id)` foreign keys; RLS `WITH CHECK`; tested | Low |
| **T-13** | Elevation | **Forged institute switch** using B's ID without membership | Membership re-check on switch and every request; 404 + security event | Low |
| **T-14** | Info disclosure | **Shared-user confusion** (TA-2): token bound to A used on B's host | Host is only a hint; membership bound to session decides; tested with a shared-user fixture | Low |
| **T-15** | Info disclosure | **Missing tenant filter** in new code, raw SQL, or reporting query | ORM raises without context; RLS returns zero rows; raw SQL lint + review; meta-test fails if an endpoint is not in the isolation suite | Low |
| **T-16** | Info disclosure | **GUC leakage through pooled connections** | `set_config(…, true)` (transaction-local) + every request/job in a transaction; test that a fresh transaction has no GUC | Low |
| **T-17** | Info disclosure | **Background job runs with wrong/no tenant** | `TenantTask` requires tenant header; re-establishes GUC; platform tasks iterate tenants explicitly | Low–Medium (until built: GAP-013) |
| **T-18** | Info disclosure | **Cache key collision** | Mandatory `t:{tenant_id}:` prefix through a helper; direct cache use linted | Low |
| **T-19** | Info disclosure | **File/export URL guessing or sharing** | Tenant-prefixed random keys; private buckets; short-lived signed URLs after authorization; no public links | Low–Medium (sharing of a valid short-lived link remains possible) |
| **T-20** | Info disclosure | **Search index returns other tenants' records** | Tenant filter enforced in the search wrapper (PostgreSQL FTS runs under RLS in MVP) | Low |
| **T-21** | Info disclosure | **Global identity enumeration** (AUD-009): app role can read all `identity_user` rows; an injection or ORM misuse exposes users of every tenant | **New control:** self-row RLS on identity tables for the app role (`user_id = app.user_id`), plus a narrowly-scoped identity service path (login lookup by hashed identifier) using `SECURITY DEFINER` functions or a separate role | **Medium until implemented** |
| **T-22** | Info disclosure | **Invitation leaks other memberships** ("this email already belongs to institute X") | Inviting tenant learns nothing; acceptance happens on the invitee's side | Low |
| **T-23** | Info disclosure | **Aggregate/metrics side channel** exposing one tenant's data to platform analysts or other tenants | Platform metrics are aggregated, non-PII; no tenant sees another tenant's metrics | Low |
| **T-24** | DoS | **Noisy neighbour** (heavy export, import, bulk SMS) degrades other tenants | Per-tenant rate limits, job concurrency caps, queue separation, quotas | Medium |

### TB-3: Platform realm ↔ tenant realm

| ID | STRIDE | Threat | Controls | Residual |
|---|---|---|---|---|
| T-30 | Elevation | Platform staff browse tenant data at will | No tenant membership; access only via support access grant (reason, ticket, expiry ≤ 8 h, tenant-visible, revocable); sensitive actions blocked under impersonation | **Medium until built** (AUD-010) |
| T-31 | Repudiation | Staff deny actions taken during support access | Audit entries carry `impersonator_user_id`; tenant admins can view them | Low |
| T-32 | Spoofing | Platform console account takeover | Mandatory MFA (phishing-resistant passkeys recommended for Super Admin), IP allow-list, short sessions | Low–Medium |
| T-33 | Elevation | Tenant role contains `platform.*` permissions | Realm column with DB constraint; separate guard | Low |
| T-34 | Elevation | Platform Analyst sees PII | Analyst role restricted to aggregated metrics tables | Low |

### TB-5: Application → database

| ID | STRIDE | Threat | Controls | Residual |
|---|---|---|---|---|
| T-40 | Elevation | App role bypasses RLS | App role is not table owner, `NOBYPASSRLS`, `FORCE ROW LEVEL SECURITY` on all tenant tables; CI linter for RLS presence | Low |
| T-41 | Elevation | Owner/migration credentials used at runtime or leaked | Owner role `NOLOGIN` in production; migrations run via a separate deploy identity; credentials only in the secrets manager (GAP-018) | Medium until hardened |
| T-42 | Tampering | Audit log modification | App role has INSERT/SELECT only; per-tenant hash chain; periodic export to write-once storage | Low |
| T-43 | Tampering | Mutation of issued financial/academic documents | Service-level immutability + DB triggers/constraints rejecting updates to issued documents; corrections as new documents | Low |
| T-44 | Info disclosure | Backup or replica exposure | Encrypted backups (KMS); restricted access; no production data in lower environments | Low |

### TB-6 / TB-7: External providers

| ID | STRIDE | Threat | Controls | Residual |
|---|---|---|---|---|
| T-50 | Spoofing | Forged payment webhook marks an invoice paid | Signature verification with per-merchant secret; server-side status fetch from gateway; amount and currency check; idempotency on provider event ID | Low |
| T-51 | Tampering | Webhook replay / double allocation | Unique provider event ID; row locks during allocation; concurrency tests | Low |
| T-52 | Info disclosure | Sensitive data in SMS/push/email | Templates reviewed; no marks, health or ID data in SMS/push; links require login | Low |
| T-53 | Spoofing | Tenant sends phishing SMS/email using platform sender | Template approval for SMS (DLT), sender verification, per-tenant quotas, abuse monitoring | Medium |
| T-54 | Tampering | Malicious dependency (supply chain) | Lockfiles, dependency scanning, SBOM, pinned base images, image signing | Medium |
| T-55 | Info disclosure | Provider credential leak | Secrets manager, rotation runbooks, least-privilege API keys | Low |

### TB-8: Anonymous public endpoints

| ID | STRIDE | Threat | Controls | Residual |
|---|---|---|---|---|
| T-60 | Tampering | Malicious uploads in admission applications | Size/type limits, content sniffing, malware scan before staff can open | Medium until AV is built |
| T-61 | Info disclosure | Verification page leaks student data | Verification by unguessable code; shows only what the certificate states | Low |
| T-62 | DoS / spam | Fake tenant registrations | CAPTCHA, email/phone verification, platform approval before provisioning | Low |

## 4. Within-tenant threats (object-level authorization)

| ID | Threat | Controls |
|---|---|---|
| T-70 | Student/guardian views another student's results or fees | `self` / `linked` scopes compiled into query filters; guardian-link permission flags |
| T-71 | Faculty edits marks/attendance outside their sections | Derived `subject_offering`/`section` scopes; edit windows; post-window edits need a separate permission and reason |
| T-72 | Accountant approves own concession/refund | Separation-of-duties rule for approve/verify/publish actions |
| T-73 | Branch Admin sees other branches | Branch scope on assignments; lists and details use the same filter |
| T-74 | Mass export of student PII | Export permission separate from view; sensitive-field masking unless explicitly permitted; audit; alert on large exports |
| T-75 | Former staff retain access | Ending a membership revokes sessions immediately; access reviews |
| T-76 | Tenant locks itself out | Last-owner/last-admin protection; system-critical permissions cannot be denied to the Owner role |

## 5. Children's data and privacy (India; legal review required)

| ID | Concern | Proposed control | Decision |
|---|---|---|---|
| P-01 | Processing personal data of children requires verifiable consent of a parent/lawful guardian under the DPDP Act 2023 (subject to exemptions that may apply to educational institutions under the Rules) | Consent records per guardian with version, channel and timestamp; the institute is the data fiduciary and YADUNEX the processor (to be confirmed contractually) | DEC-023 |
| P-02 | No tracking, behavioural monitoring or targeted advertising directed at children | No third-party analytics or ad SDKs in student/guardian surfaces; product analytics only aggregated and first-party | DEC-023 |
| P-03 | Data minimisation | Configurable forms collect only needed fields; sensitive fields optional and encrypted | — |
| P-04 | Breach notification | Incident runbook includes notification to affected institutes and the regulator within the timelines the Rules specify | DEC-023 |
| P-05 | Data residency | Primary and DR regions in India | DEC-011 |
| P-06 | Retention vs erasure | Academic and financial records retained per statutory requirements; erasure requests handled by the institute; no automatic deletion on subscription expiry | DEC-013 |

## 6. Isolation control verification plan

| Control | Verification |
|---|---|
| RLS on all tenant tables | DB test: with the app role and no GUC, every tenant table returns 0 rows; with GUC = A, B's rows are invisible and inserts for B fail |
| Composite FKs | Migration linter; negative tests referencing B's IDs from A |
| Endpoint isolation | Auto-generated cross-tenant suite for every endpoint and method; meta-test for coverage |
| Identity table protection (new) | DB test: app role with `app.user_id = U` sees only U's identity rows |
| Jobs | Tenant task in A cannot read B; task without tenant fails |
| Files | A cannot presign or download B's keys; key prefix assertion |
| Cache | Same logical key in A and B resolves to different entries |
| Support access | Grant required, visible, expires, blocked actions enforced, audited |
| External | Webhook signature, replay, and amount-mismatch tests |
| Periodic | Internal review each release; external penetration test before GA |

## 7. Never-log and masking list (GAP-020)

The following must never appear in application logs, traces, error reports, analytics events or exported reports unless the report explicitly permits and the viewer holds the matching permission:

- Passwords, password hashes, OTPs, MFA secrets, recovery codes, reset tokens, access/refresh tokens, session cookies, API keys, webhook secrets.
- Government ID numbers (e.g. Aadhaar), bank account / card details, UPI IDs.
- Health/medical notes, disability information, caste/category details.
- Full date of birth combined with name in logs.
- Marks, results and fee balances in push notification payloads or SMS text beyond what templates allow.
- Request and response bodies of authentication, payment and profile endpoints (error tracking must scrub bodies).

Logs carry `request_id`, `tenant_id`, `user_id` (opaque IDs) for correlation.

## 8. Top residual risks (to the risk register)

| Rank | Risk | Current residual | After proposed controls |
|---|---|---|---|
| 1 | Unapproved, unreviewed code becomes production (governance) | High | Low after conformance review |
| 2 | Global identity enumeration (T-21) | Medium | Low |
| 3 | Platform staff access without grants (T-30) | Medium | Low |
| 4 | Payment fraud via webhooks (T-50/51) when fees are built | Medium | Low |
| 5 | Children's-data compliance gaps (P-01–P-04) | Medium–High | Low–Medium (legal review) |
| 6 | Noisy neighbour (T-24) | Medium | Low–Medium |
| 7 | Malicious uploads (T-60) | Medium | Low |
