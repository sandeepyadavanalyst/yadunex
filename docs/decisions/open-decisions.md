# YADUNEX — Open Decisions and Decision Log

| Field | Value |
|---|---|
| Version | 1.6 |
| Date | 2026-12-07 |
| Owner | Product owner (user) |
| Status | **Architecture approved 2026-12-07.** 19 of 28 decisions approved, plus approval pack sections 8–11. 9 Phase/Commercial decisions open. Next step per DEC-001 (B): conformance review of existing code (documentation) before any code change. |

> **Rule (CLAUDE.md §2, §11):** no application code, migrations, dependency installation or framework initialisation until the decisions marked **Gate: Architecture** are approved. A recommendation is not a decision. Approved decisions are never changed silently: changes need a new entry that references the old one.

## 1. How to approve
Reply with the decision IDs and your choice, for example:

> Approve DEC-001 (Option B), DEC-003 (recommended), DEC-007 (recommended, but keep Inventory Manager as a default). Defer DEC-011.

Each approved decision will be recorded in §4 with the date and wording, and the affected ADR will be marked Accepted.

## 2. Decision summary

Gate legend: **Architecture** = must be decided before any code work resumes. **Phase** = needed before the named phase. **Commercial** = business decision, does not block architecture.

| ID | Decision | Recommendation | Gate | Status |
|---|---|---|---|---|
| DEC-001 | Status of existing code (Phases 2–6) | **B: freeze, keep as reference, conformance review before reuse** | Architecture | **Approved 2026-12-07 (Option B)** |
| DEC-002 | Canonical repository (`yadunex` vs `yadunexgen`) | `yadunex` canonical; review `yadunexgen` content separately | Architecture | **Approved 2026-12-07** |
| DEC-003 | Multi-tenancy model | **Shared PostgreSQL DB + shared schema + `tenant_id` + RLS** | Architecture | **Approved 2026-12-07** |
| DEC-004 | Hybrid / dedicated-database tier | Design for it (data-placement abstraction), do not build in MVP | Architecture | **Approved 2026-12-07** |
| DEC-005 | Identity model | Global identity + per-tenant membership + per-tenant person profile | Architecture | **Approved 2026-12-07** |
| DEC-006 | Business term for "campus" | "Branch" in UI and docs; label configurable per tenant | Architecture | **Approved 2026-12-07** |
| DEC-007 | Role catalogue | Adopt the `CLAUDE.md` roles as default templates (6 platform, 11 institute) | Architecture | **Approved 2026-12-07** |
| DEC-008 | Permission scope hierarchy | Tenant → branch → (department) → program → section → subject offering; plus self/linked | Architecture | **Approved 2026-12-07** |
| DEC-009 | Isolation hardening set | Identity self-row RLS, no BYPASSRLS in request path, support grants, one CSRF design, immediate revocation | Architecture | **Approved 2026-12-07** |
| DEC-010 | Launch market and jurisdiction | India (Maharashtra first); DPDP Act 2023; GST | Architecture | **Approved 2026-12-07** |
| DEC-011 | Cloud provider and regions | India primary + India DR region; provider by commercial evaluation (AWS Mumbai/Hyderabad as default) | Phase (infra) | Awaiting approval |
| DEC-012 | Fee payment model and gateway | Institute's own merchant account via adapter; first gateway by commercial evaluation | Phase (fees) | Awaiting approval |
| DEC-013 | Subscription expiry and data retention | Never auto-delete; read-only; deletion only on explicit owner request after export and statutory retention | Architecture | **Approved 2026-12-07** |
| DEC-014 | Plan catalogue | Approve entitlement **dimensions** only; names/prices remain open | Commercial | Awaiting approval |
| DEC-015 | Academic model | Board/university reference catalogue + tenant affiliations + programs/streams/levels/medium/delivery mode; enrolment per year | Architecture | **Approved 2026-12-07** |
| DEC-016 | MVP scope | As in [mvp-scope.md](../project/mvp-scope.md) | Architecture | **Approved 2026-12-07** |
| DEC-017 | Mobile framework | React Native (Expo) | Architecture | **Approved 2026-12-07** |
| DEC-018 | Technology stack | Django/DRF, PostgreSQL 16+, Redis, Celery, Next.js, Expo | Architecture | **Approved 2026-12-07** |
| DEC-019 | SMS / WhatsApp / email providers | DLT-capable SMS provider; email provider with domain verification; WhatsApp later | Phase (communication) | Awaiting approval |
| DEC-020 | Launch UI languages | English, Marathi, Hindi | Phase (clients) | Awaiting approval |
| DEC-021 | Platform domain name | Placeholder `yadunex.app` | Commercial | Awaiting approval |
| DEC-022 | Modules outside `CLAUDE.md` scope | Defer library, hostel, transport, inventory, procurement, placement, alumni, helpdesk, events | Architecture | **Approved 2026-12-07** |
| DEC-023 | Children's data / DPDP compliance approach | Institute = data fiduciary, YADUNEX = processor; guardian consent records; legal review before pilot | Phase (pilot) | Awaiting approval |
| DEC-024 | Student login age | No own login below a tenant-configurable standard (default Std 5); guardian acts | Phase (people) | Awaiting approval |
| DEC-025 | Tenant registration and approval | Public self-registration + verification + platform approval; sales-led creation also allowed | Architecture | **Approved 2026-12-07** |
| DEC-026 | Organization (multi-institute group) layer | Defer; each institute is a tenant | Architecture | **Approved 2026-12-07** |
| DEC-027 | Offline scope on mobile | Attendance capture + read caches only | Architecture | **Approved 2026-12-07** |
| DEC-028 | Curriculum/textbook content in product | No board textbook or question content until licensing is cleared; curriculum structure as templates only | Phase (academics) | Awaiting approval |

## 3. Decision details

### DEC-001 — Status of existing implementation
**Context.** The repository contains Phase 2–6 code built before architecture approval (AUD-001). `CLAUDE.md` forbids code before approval.

| Option | Description | Pros | Cons |
|---|---|---|---|
| A. Ratify as baseline | Approve the architecture and accept existing code as the starting point | Fastest | Accepts unreviewed code; gaps (identity RLS, roles, academic model) carried in |
| **B. Freeze + conformance review (recommended)** | Keep code read-only; after approval, review it against the approved architecture and produce a remediation backlog; reuse what conforms | Preserves investment; restores governance | Review effort (est. 1–2 weeks) |
| C. Rebuild | Start again from the approved docs | Cleanest governance | Discards substantial work; slowest |

**Recommendation:** B. No code is changed until approval; the review itself is documentation work.

### DEC-002 — Canonical repository
`yadunex` and `yadunexgen` have identical docs and diverged code. **Recommendation:** `yadunex` is canonical; `yadunexgen` additions (CBSE/State Board Std 6–10 curriculum content, question banks, boards page) are reviewed under DEC-028 and DEC-015 before any merge; `yadunexgen` is archived afterwards.

### DEC-003 — Multi-tenancy model
Full evaluation in the [approval pack §6](../architecture/architecture-approval-pack.md#6-multi-tenancy-evaluation). **Recommendation:** shared PostgreSQL database, shared schema, `tenant_id` on every tenant row, RLS (`ENABLE` + `FORCE`) with a transaction-local tenant setting, composite tenant foreign keys, non-owner `NOBYPASSRLS` runtime role, plus application-layer scoping.
**Alternatives:** schema-per-tenant; database-per-tenant; hybrid.

### DEC-004 — Hybrid / dedicated tier
**Recommendation:** keep the data-placement abstraction in the design (all data access via a router; UUIDv7 keys), but build no dedicated-DB tooling until a paying customer requires it.

### DEC-005 — Identity model
**Recommendation:** one global login identity per person (credentials only); access to a tenant only via an active membership; all personal data in tenant-owned profiles; tenants cannot discover a person's other memberships.

### DEC-006 — Branch vs campus
**Recommendation:** "Branch" is the canonical business term (matches `CLAUDE.md` and common Indian usage); tenants may relabel it as "Campus". Physical names in code/DB decided in the conformance review.

### DEC-007 — Role catalogue
**Recommendation:**
- Platform: SaaS Super Admin, Platform Operations Admin, Subscription Manager, Billing Administrator, Support Administrator, Platform Analyst (optional extra: Platform Auditor).
- Institute templates: Institute Owner, Institute Admin, Director, Branch Admin, Academic Coordinator, Admission Officer, Accountant, Faculty, Examination Controller, Student, Parent/Guardian. Additional optional pack: Class Teacher, Head of Department, Receptionist, Inventory Manager.
- **Institute Owner:** exactly one or more owners per tenant; holds contract, billing, ownership transfer and data export; cannot be removed by an Institute Admin; ownership transfer requires the current owner's confirmation (or platform-verified process if the owner is unavailable).
**Open sub-question:** is more than one Owner allowed?

### DEC-008 — Permission scope hierarchy
**Recommendation:** permissions `module.resource.action`, roles as tenant data, assignments scoped to tenant, branch, department, program, section, or subject offering, plus relationship scopes (self, linked students). Deny wins; user overrides beat role grants; default deny; record policies compiled to queries.

### DEC-009 — Isolation hardening set
**Recommendation (all required for MVP):**
1. Self-row RLS on identity tables; login lookup via a narrow function.
2. No `BYPASSRLS` role in any request path; platform jobs iterate tenants under tenant context.
3. Support access grants (time-boxed, reason, tenant-visible, revocable, audited).
4. Single web CSRF design: BFF + `SameSite=Strict` + Origin check + custom header.
5. Immediate session revocation when a membership ends; membership cache invalidation target < 5 s.
6. Owner/migration DB role `NOLOGIN` in production.

### DEC-010 — Launch market
**Recommendation:** India, starting with Maharashtra. Implications: DPDP Act 2023 (legal review), GST on SaaS invoices, INR, Indian payment gateways, DLT-registered SMS, India data residency, Marathi/Hindi.

### DEC-011 — Cloud provider and regions
**Recommendation:** primary and DR regions both in India. AWS (Mumbai + Hyderabad) as a default, subject to a commercial comparison with GCP and Azure (all offer two Indian regions).

### DEC-012 — Fee payment model
| Option | Description | Pros | Cons |
|---|---|---|---|
| **A. Institute's own merchant account (recommended)** | Each institute onboards with a gateway; YADUNEX stores a secret reference and creates orders on its behalf | Platform never holds funds; simpler regulation; settlements go straight to the institute | Each institute must complete gateway KYC |
| B. Platform as aggregator / marketplace split | YADUNEX collects and splits funds | Single onboarding | Payment-aggregator regulation and liability; reconciliation complexity |

First provider chosen commercially (Razorpay, Cashfree, PayU or similar); all behind one adapter.

### DEC-013 — Subscription expiry and data retention (resolves CON-005)
**Recommendation:**
1. Expiry, non-payment or cancellation **never** deletes academic or financial records.
2. States: grace → suspended (**read-only**) → closed (login limited to the Institute Owner for export and billing). Guardians can still view results and pay outstanding fees during read-only: **confirm**.
3. Deletion happens only when the Institute Owner submits a verified offboarding request, after a full export is offered, and only for data classes whose statutory retention period has ended. Academic records may be retained indefinitely as required.
4. Every deletion produces a certificate and an audit entry.
This supersedes the automatic crypto-shred rule in `docs/06` §5 and `docs/08` §5 **once approved**.

### DEC-014 — Plan catalogue
**Recommendation:** approve the entitlement dimensions (modules, branches, students, staff users, storage, messages per month, custom domain, support level). Plan names, prices and values remain open; seed data is labelled as placeholders.

### DEC-015 — Academic model
**Recommendation:** as in [erd-design-plan.md](../data/erd-design-plan.md) §5.3: platform-curated `education_board`, `university`, `curriculum_template` (data, versioned); tenant `affiliation`, `program` (category: pre-primary, school, junior college, degree, coaching), `stream`, `program_level`, `medium_of_instruction`, `section` with `delivery_mode`, `subject_offering`, and **enrolment per academic year**. Attendance, fees, marks and submissions reference the enrolment. Board-specific details validated by a named academic expert.

### DEC-016 — MVP scope
**Recommendation:** approve [mvp-scope.md](../project/mvp-scope.md) §2–§5.

### DEC-017 — Mobile framework
**Recommendation:** React Native with Expo (TypeScript), as in ADR-003.

### DEC-018 — Technology stack
**Recommendation:** see [technology-stack-recommendation.md](../architecture/technology-stack-recommendation.md).

### DEC-019 — Messaging providers
**Recommendation:** an SMS provider with DLT support, an email provider with per-tenant domain verification, push via FCM/APNs; WhatsApp after MVP. Message volumes metered per tenant.

### DEC-020 — Languages
**Recommendation:** English, Marathi, Hindi for guardian/student/faculty mobile screens; English for administration at MVP, Marathi admin screens later.

### DEC-021 — Domain name
Open; docs use `yadunex.app` as a placeholder.

### DEC-022 — Out-of-scope modules
**Recommendation:** remove library, hostel, transport, inventory, procurement, placement, alumni, helpdesk and events from the committed product scope; keep them as a future backlog. Existing documentation that lists them (`docs/01` §7) is treated as historical.

### DEC-023 — Children's data compliance
**Recommendation:** institute = data fiduciary, YADUNEX = data processor (contract); verifiable guardian consent recorded; no third-party trackers or ads on student/guardian surfaces; India data residency; breach runbook. **External legal review before the pilot.**

### DEC-024 — Student login age
**Recommendation:** tenant setting "students receive logins from Std N" (default Std 5); below that, guardians only.

### DEC-025 — Tenant registration
**Recommendation:** public form → email/phone verification → platform review (institute legitimacy, duplicate check) → approval → automatic provisioning from a chosen template → owner invitation. Platform staff may also create tenants directly (sales-led). Rejections recorded with a reason.

### DEC-026 — Organization layer
**Recommendation:** defer. Each institute is its own tenant; multi-institute trusts are a later feature.

### DEC-027 — Mobile offline scope
**Recommendation:** offline capture only for attendance; offline read caches for timetable, profile, announcements and published results. Everything else online.

### DEC-028 — Curriculum content
**Recommendation:** ship academic **structure** templates only. Do not ship textbook text, chapter content or question banks derived from board publications until rights are confirmed in writing.

## 4. Decision log (approved decisions)

| Date | ID | Decision as approved | Approved by | Supersedes |
|---|---|---|---|---|
| 2026-12-07 | DEC-001 | **Option B.** Existing Phase 2–6 code is frozen and kept as a reference implementation. No changes to it until the architecture gate is passed. After approval, a conformance review against the approved architecture produces a remediation backlog and a reuse decision per module. | User | — |
| 2026-12-07 | DEC-003 | **Shared PostgreSQL database + shared schema + `tenant_id` on every tenant row + RLS** (`ENABLE` + `FORCE`, transaction-local tenant setting, non-owner `NOBYPASSRLS` runtime role), composite tenant foreign keys and application-layer scoping, as in approval pack §6–§7. | User | ADR-002 status Proposed → Accepted |
| 2026-12-07 | DEC-013 | **No automatic deletion.** Subscription expiry, non-payment or cancellation never deletes academic or financial records; the tenant becomes read-only, then closed (Owner may log in for export and billing). Deletion only on a verified offboarding request by the Institute Owner, after a full export is offered, and only for data whose statutory retention has ended; each deletion is certified and audited. Sub-question (guardian fee payment during read-only) remains open. | User | `docs/06` §3 and §5 (archive → crypto-shred), `docs/08` §5 (tenant data after cancellation); recorded as ADR-011 |
| 2026-12-07 | DEC-002 | **`yadunex` is the canonical repository.** `yadunexgen` is not merged; its additions (CBSE / State Board Std 6–10 curriculum content, question banks, boards page) are reviewed under DEC-015 and DEC-028 before anything is ported. `yadunexgen` is archived afterwards. | User | — |
| 2026-12-07 | DEC-007 | **Role catalogue per `CLAUDE.md`.** Platform: SaaS Super Admin, Platform Operations Admin, Subscription Manager, Billing Administrator, Support Administrator, Platform Analyst (Platform Auditor optional). Institute templates: Institute Owner, Institute Admin, Director, Branch Admin, Academic Coordinator, Admission Officer, Accountant, Faculty, Examination Controller, Student, Parent/Guardian; optional pack: Class Teacher, Head of Department, Receptionist, Inventory Manager. Institute Owner holds contract, billing, ownership transfer and data export and cannot be removed by an Institute Admin. Sub-question open: more than one Owner per tenant? | User | `docs/05` §3 and §5 role lists; recorded as ADR-012 |
| 2026-12-07 | DEC-015 | **Configurable academic model** per `docs/data/erd-design-plan.md` §5.3: platform-curated board, university and curriculum-template reference catalogue (data, versioned, validated by a domain expert); tenant affiliations, programs (category), streams, program levels, medium of instruction, sections with delivery mode (offline/online/hybrid), subject offerings; permanent student record with **one enrolment per academic year**; attendance, fees, marks and submissions reference the enrolment. | User | `docs/07` §2 academic model (extended); recorded as ADR-013 |
| 2026-12-07 | DEC-016 | **MVP scope and acceptance criteria** as in `docs/project/mvp-scope.md` §2–§5. Modules listed there as out of scope are excluded from the MVP; whether they leave the long-term product scope remains DEC-022. | User | `docs/12` §2.1 pilot scope |
| 2026-12-07 | DEC-005 | **Identity model:** one global identity per person holding credentials and authentication factors only; access to a tenant only through an `active` membership; all personal data in tenant-owned person profiles; tenants cannot discover a person's other memberships; students may exist without a login; ending a membership revokes its sessions. | User | ADR-004 status Proposed → Accepted |
| 2026-12-07 | DEC-008 | **Permission scopes:** permissions `module.resource.action`; roles are tenant data; assignments scoped to tenant → branch → department (optional) → program (and stream) → section/batch → subject offering, plus relationship scopes self and linked; a grant covers its node and descendants; faculty scopes derived from teaching assignments; resolution user deny > user allow > role deny > role allow > default deny; record policies compiled into queries. | User | ADR-005 status Proposed → Accepted |
| 2026-12-07 | DEC-009 | **Isolation hardening set (all required for MVP):** (1) self-row RLS on identity tables, login lookup via a narrow function; (2) no `BYPASSRLS` role in any application path, platform jobs iterate tenants under tenant context; (3) support access grants (time-boxed ≤ 8 h, reason, ticket, tenant-visible, revocable, audited, sensitive actions blocked); (4) single web CSRF design: BFF + `SameSite=Strict` + Origin check + custom header; (5) immediate session revocation when a membership ends, cache invalidation target < 5 s; (6) owner/migration DB role `NOLOGIN` in production. | User | `docs/03` §5.2 `yadunex_platform BYPASSRLS` role; `docs/09` §3.1 `SameSite=Lax` + `yx_csrf` design; recorded as ADR-014 |
| 2026-12-07 | DEC-018 | **Technology stack** per `docs/architecture/technology-stack-recommendation.md`: Python 3.12+, Django 5.x + DRF, drf-spectacular (OpenAPI 3.1), Celery; PostgreSQL 16+ with PgBouncer (transaction mode); Redis 7; S3-compatible storage with KMS; PostgreSQL full-text search for MVP; Next.js for the web portal and a separate platform console; Terraform; OpenTelemetry. The mobile framework line (React Native / Expo) is formally DEC-017, still open. | User | ADR-001 status Proposed → Accepted |
| 2026-12-07 | DEC-004 | **Hybrid / dedicated tier designed for, not built.** All data access goes through a tenant-keyed router and keys are UUIDv7 so a tenant can later move to a dedicated database without business-code changes; no dedicated-database tooling is built until a paying customer requires it. | User | Addendum to ADR-002 |
| 2026-12-07 | DEC-006 | **"Branch" is the canonical business term** in UI and documentation; tenants may relabel it (e.g. "Campus"). Physical names in code and database are decided in the conformance review. | User | Terminology in `docs/00`–`docs/14` ("campus") treated as a synonym; recorded as ADR-015 |
| 2026-12-07 | DEC-010 | **Launch market: India, Maharashtra first.** Implications: DPDP Act 2023 (legal review, DEC-023), GST on SaaS invoices, INR, Indian payment gateways (DEC-012), DLT-registered SMS (DEC-019), India data residency (DEC-011), Marathi and Hindi (DEC-020). | User | `docs/00` D1; `docs/01` assumption A1; recorded as ADR-016 |
| 2026-12-07 | DEC-017 | **Mobile: React Native with Expo (TypeScript)** for Android and iOS. | User | `docs/00` D4; ADR-003 status Proposed → Accepted |
| 2026-12-07 | DEC-022 | **Product scope = `CLAUDE.md` §3.** Library, hostel, transport, inventory and assets, procurement and expenses, placement, alumni, helpdesk and events are removed from the committed product scope and kept as a future backlog. Existing code for them: none built. | User | `docs/01` §7 (34-module scope), `docs/04` matrix rows for those modules; recorded as ADR-017 |
| 2026-12-07 | DEC-025 | **Tenant registration:** public form → email and phone verification → platform review (legitimacy, duplicates) → approval or recorded rejection → idempotent automatic provisioning from a chosen template → Institute Owner invitation. Platform staff may also create tenants directly (sales-led). | User | Recorded as ADR-018 |
| 2026-12-07 | DEC-026 | **Organization layer deferred.** Each institute is its own tenant; multi-institute groups (trusts) and consolidated group reporting are a later feature. | User | `docs/03` §3–§4 organization concept and FR-TEN-004 (deferred); recorded as ADR-019 |
| 2026-12-07 | DEC-027 | **Mobile offline scope:** offline capture only for attendance; offline read caches for timetable, own profile, announcements and published results; everything else requires connectivity. Offline writes are idempotent and re-authorized at sync time. | User | Narrows `docs/09` §5.7 (drops offline assignment-submission drafts); recorded as ADR-020 |
| 2026-12-07 | PACK-08–11 | **Approval pack checklist items 8–11 approved as recommended:** module boundaries and data ownership (`component-architecture.md`), API architecture and OpenAPI plan (pack §15, `tenant-request-lifecycle.md`), security architecture and threat model (pack §16, `docs/security/tenant-threat-model.md`), deployment/backup/DR targets (pack §17: India primary + DR region, RPO ≤ 15 min, RTO ≤ 30 min instance / ≤ 4 h region, PITR 35 days, quarterly restore drills). Cloud provider/region remains DEC-011. **With this, the architecture is approved.** | User | — |

## 5. Documentation-process log

Changes made to documentation in this session. These are documentation actions, not architecture approvals.

| Date | Action | Files |
|---|---|---|
| 2026-12-07 | Committed the user-supplied `CLAUDE.md` to the repository root | `CLAUDE.md` |
| 2026-12-07 | Documentation audit against `CLAUDE.md` | `docs/audit/documentation-audit.md` |
| 2026-12-07 | Requirements gap analysis | `docs/audit/requirements-gap-analysis.md` |
| 2026-12-07 | Architecture approval pack and supporting architecture documents | `docs/architecture/*.md` |
| 2026-12-07 | Tenant isolation threat model | `docs/security/tenant-threat-model.md` |
| 2026-12-07 | ERD design plan and entity catalogue | `docs/data/erd-design-plan.md` |
| 2026-12-07 | MVP scope and acceptance criteria | `docs/project/mvp-scope.md` |
| 2026-12-07 | This decision log | `docs/decisions/open-decisions.md` |
| 2026-12-07 | Existing documents `docs/00`–`docs/14` and ADRs left **unchanged**; conflicts are recorded in the audit and resolved only after approval | — |
| 2026-12-07 | Recorded approval of DEC-001 (B), DEC-003, DEC-013 | this file |
| 2026-12-07 | ADR-002 marked Accepted; ADR-011 (no automatic deletion) added as Accepted | `docs/adr/ADR-002-tenancy-shared-schema-rls.md`, `docs/adr/ADR-011-no-automatic-deletion.md` |
| 2026-12-07 | Superseded notices added (content kept for history) | `docs/06-subscription-entitlement-architecture.md`, `docs/08-data-dictionary.md` |
| 2026-12-07 | Approval pack status and checklist updated | `docs/architecture/architecture-approval-pack.md` |
| 2026-12-07 | Recorded approval of DEC-002, DEC-007, DEC-015, DEC-016 | this file |
| 2026-12-07 | ADR-012 (role catalogue) and ADR-013 (academic model) added as Accepted; superseded notices in `docs/05` | `docs/adr/`, `docs/05-rbac-permission-matrix.md` |
| 2026-12-07 | Status updated: MVP scope approved; academic sections of ERD plan approved; approval pack checklist | `docs/project/mvp-scope.md`, `docs/data/erd-design-plan.md`, `docs/architecture/architecture-approval-pack.md` |
| 2026-12-07 | Recorded approval of DEC-005, DEC-008, DEC-009, DEC-018 | this file |
| 2026-12-07 | ADR-001, ADR-004, ADR-005 marked Accepted; ADR-014 (isolation hardening) added; superseded notices in `docs/03` §5.2 and `docs/09` §3.1; tech stack and approval pack status updated | `docs/adr/`, `docs/03-multi-tenant-architecture.md`, `docs/09-api-architecture.md`, `docs/architecture/*.md` |
| 2026-12-07 | Recorded approval of DEC-004, DEC-006, DEC-010, DEC-017 | this file |
| 2026-12-07 | ADR-003 marked Accepted; ADR-002 addendum (DEC-004); ADR-015 (branch terminology) and ADR-016 (launch market) added; resolved notices in `docs/00` D1/D4 and `docs/01` A1/A2; approval pack status updated | `docs/adr/`, `docs/00-REVIEW-SUMMARY.md`, `docs/01-PRD.md`, `docs/architecture/architecture-approval-pack.md`, `docs/architecture/technology-stack-recommendation.md` |
| 2026-12-07 | Recorded approval of DEC-022, DEC-025, DEC-026, DEC-027; architecture gate decisions complete | this file |
| 2026-12-07 | ADR-017 to ADR-020 added; superseded/deferred notices in `docs/01` §7, `docs/02` FR-TEN-004, `docs/03` §3, `docs/09` §5.7; approval pack status and checklist updated | `docs/adr/`, `docs/01-PRD.md`, `docs/02-SRS.md`, `docs/03-multi-tenant-architecture.md`, `docs/09-api-architecture.md`, `docs/architecture/architecture-approval-pack.md` |
| 2026-12-07 | Recorded approval of pack sections 8–11; architecture approval complete; status set to Approved on system context, component architecture, tenant request lifecycle and threat model; `CLAUDE.md` approval note updated | this file, `docs/architecture/*.md`, `docs/security/tenant-threat-model.md`, `CLAUDE.md` |
