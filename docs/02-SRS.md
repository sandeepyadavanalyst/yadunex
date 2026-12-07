# YADUNEX — Software Requirements Specification (SRS)

| Field | Value |
|---|---|
| Document | SRS — Deliverable #2 |
| Version | 0.1 (Draft for technical review) |
| Conventions | **MUST** = mandatory for the stated release; **SHOULD** = expected unless a justified exception exists; **MAY** = optional. Requirement IDs are stable and referenced by tests. |

---

## 1. Introduction

### 1.1 Purpose
This document specifies the functional and non-functional requirements of the YADUNEX platform. It is the contract between product, engineering and QA. Every MUST requirement maps to at least one automated test (see `13-testing-strategy.md`, traceability matrix).

### 1.2 Definitions

| Term | Definition |
|---|---|
| Platform | The single YADUNEX deployment, operated by the vendor. |
| Organization | An optional legal/commercial group that owns one or more institutes, for example a school trust or education group. |
| Institute / Tenant | The unit of data isolation and subscription. `tenant_id` ≡ `institute.id`. |
| Campus | A physical or logical branch of an institute. It is the second-level scope. |
| Membership | The link between a global user identity and an institute. It is the only way a user gains access to tenant data. |
| Role | A named, tenant-owned set of permissions, usually cloned from a platform role template. |
| Role Assignment | Membership × Role × Scope (institute / campus / department / program / section / subject). |
| Entitlement | A capability (module, feature or limit) the institute is allowed to use because of its subscription. |
| Scope | The organizational node over which a role assignment applies. |
| Module | A bounded functional area with its own models, services, APIs, permissions and settings. |

### 1.3 Actors
Platform Super Admin, Platform Support, Platform Billing, Institute Admin, Director, Campus Admin, Coordinator, Finance Manager, Examination Controller, Inventory Manager, Faculty, Staff, Student, Guardian, Applicant (unauthenticated or pre-admission), External systems (payment gateway, SMS/email/push providers, SSO IdP, accounting system).

---

## 2. Functional requirements — Platform core

### 2.1 Platform administration (FR-PLT)

| ID | Requirement | Release |
|---|---|---|
| FR-PLT-001 | The system MUST provide a platform admin console. It must be separated from tenant applications by authentication realm, by route (`/platform` API namespace, separate host `admin.<domain>`) and by permission model. | R0 |
| FR-PLT-002 | Platform users MUST NOT be institute members by default. Access to tenant data requires an explicit, time-boxed, reason-coded **support access grant**, which is audited and visible to the tenant's admins. | R0 |
| FR-PLT-003 | Super Admin MUST be able to register a tenant directly, or approve/reject self-service registrations, with a reason. | R0 |
| FR-PLT-004 | Super Admin MUST be able to activate, suspend (read-only), deactivate (no login) and reactivate tenants. Every state change records actor, reason and timestamp. | R0 |
| FR-PLT-005 | Super Admin MUST manage the module catalog, plans, plan features/limits, per-tenant entitlement overrides and add-ons. | R0 |
| FR-PLT-006 | Super Admin MUST manage platform role templates and the permission catalog's display metadata. Permission *codes* are defined by modules in code. | R0 |
| FR-PLT-007 | The platform dashboard MUST show the KPIs listed in brief §3: institutes by status, campuses, users (total/active), students, faculty, module adoption, MRR/ARR, expiring subscriptions, storage, API usage, health and error rates, and recent activity. | R0 (basic) / R2 (full) |
| FR-PLT-008 | Super Admin MUST manage platform announcements (targeted by plan, tenant, role, or all) and maintenance windows. Maintenance windows are shown in all clients. | R1 |
| FR-PLT-009 | Super Admin MUST manage storage quotas, API rate limits and notification quotas per tenant (plan defaults plus overrides). | R0 |
| FR-PLT-010 | Super Admin MUST manage platform integrations (payment, SMS, email, push providers). Credentials are stored in a secrets vault and never displayed after entry. | R1 |
| FR-PLT-011 | Super Admin MUST view platform audit logs and security events, filterable by tenant, actor, action and time. | R0 |
| FR-PLT-012 | Super Admin SHOULD view backup status, last restore-test result and DR posture. | R2 |
| FR-PLT-013 | Super Admin MUST manage platform security policies: password policy floor, MFA requirement for platform users (mandatory), session lifetimes and IP allow-lists for the platform console. | R0 |

### 2.2 Tenancy & organization (FR-TEN)

| ID | Requirement | Release |
|---|---|---|
| FR-TEN-001 | Every tenant-owned record MUST carry a non-null `tenant_id`. The request's tenant context is set server-side from the authenticated membership. A `tenant_id` sent by the client is ignored, or rejected if it conflicts. | R0 |
| FR-TEN-002 | The system MUST enforce isolation at the ORM/service layer (auto-scoped managers) AND the database layer (PostgreSQL RLS). Failure of one layer MUST NOT expose data. | R0 |
| FR-TEN-003 | Cross-tenant foreign keys MUST be impossible. Tenant-owned child tables reference parents by `(tenant_id, id)` composite keys. | R0 |
| FR-TEN-004 | An organization MAY own multiple institutes. Organization-level users get access only through memberships in each institute. Organization-level consolidated reports are produced through an explicitly authorized aggregate pipeline. | R2 — **deferred 2026-12-07 (DEC-026 / ADR-019)** |
| FR-TEN-005 | An institute MUST support 1..N campuses, up to its plan limit. | R0 |
| FR-TEN-006 | Campus-scoped records MUST carry `campus_id`. Users whose assignments are campus-scoped MUST only see records of their campuses. | R0 |
| FR-TEN-007 | Institute profile MUST include legal name, display name, type (school/college/coaching/…), registration/affiliation numbers, tax identifiers, addresses, contacts, branding (logo, favicon, primary/secondary colour, login background), locale defaults and custom domain. | R0 |
| FR-TEN-008 | Tenant resolution MUST support (a) subdomain `slug.<platform-domain>`, (b) a verified custom domain, (c) a central login with institute picker. Domain resolution only *selects* a tenant. Authorization always checks membership. | R0 |
| FR-TEN-009 | Tenant offboarding MUST support full data export (machine-readable) and, after the retention period, verified deletion with a certificate of deletion. | R2 |
| FR-TEN-010 | The data-access layer MUST support placing a tenant on a dedicated database by changing the tenant's `data_placement` record and migrating data, without business-logic changes. | R4 (designed in R0) |

### 2.3 Identity & authentication (FR-IAM)

| ID | Requirement | Release |
|---|---|---|
| FR-IAM-001 | A person MUST have at most one global `user` identity (login by email and/or phone, verified). Tenant-specific personal data lives in tenant-owned profiles, not the global identity. | R0 |
| FR-IAM-002 | A user MAY hold memberships in multiple institutes and multiple role assignments per membership. | R0 |
| FR-IAM-003 | Passwords MUST be hashed with Argon2id. Breached-password checking (k-anonymity) SHOULD be used. The password policy is configurable per tenant, above the platform floor. | R0 |
| FR-IAM-004 | Authentication MUST support password + optional TOTP MFA (R0), OTP login via SMS/email (R1), passkeys/WebAuthn (R2), and SAML/OIDC SSO per tenant (R4). MFA MUST be mandatory for platform users and enforceable per role by tenants. | R0–R4 |
| FR-IAM-005 | Sessions: short-lived access tokens (≤ 10 min) and rotating refresh tokens with reuse detection, which revokes the token family. Web uses httpOnly Secure SameSite cookies + CSRF token. Mobile uses bearer tokens in platform secure storage. | R0 |
| FR-IAM-006 | Users MUST be able to list and revoke their active sessions/devices. Admins MUST be able to force-logout users in their tenant. | R0 |
| FR-IAM-007 | Institute switching MUST only offer institutes where the user has an active membership. Switching issues a new tenant-bound token. A forged institute selection MUST return 403/404 and raise a security event. | R0 |
| FR-IAM-008 | Account lockout / progressive delays MUST apply after repeated failed attempts, per account and per IP. | R0 |
| FR-IAM-009 | Bulk user provisioning (CSV/XLSX import with validation preview) MUST be supported for students, guardians and staff. | R1 |
| FR-IAM-010 | Guardians MUST be linkable to multiple students, and a student to multiple guardians. Each link has a relationship type, a primary-contact flag, and permissions (view results, pay fees, receive notifications, pick-up authorization). | R1 |

### 2.4 Dynamic RBAC (FR-RBAC)
Detailed in `05-rbac-permission-matrix.md`.

| ID | Requirement | Release |
|---|---|---|
| FR-RBAC-001 | Permission codes follow `module.resource.action`. Each module declares its permissions in its manifest. They are synced to the catalog on deploy. | R0 |
| FR-RBAC-002 | The 10 default roles are **platform role templates**. On tenant creation they are cloned into tenant-owned roles that the tenant may edit (except locked "system-critical" permissions on Institute Admin, which prevent tenant self-lockout). Super Admin is a platform role, not a tenant role. | R0 |
| FR-RBAC-003 | Tenants MUST be able to create, clone, edit and archive custom roles. | R0 |
| FR-RBAC-004 | Role assignments MUST carry a scope: institute, campus, department, program, section (class), subject-offering, or self/linked. Permissions apply to the scope node and its descendants. | R0 |
| FR-RBAC-005 | User-specific grants and denies MUST be supported, with optional expiry. | R0 |
| FR-RBAC-006 | Conflict resolution: explicit **deny** beats allow at the same or broader scope. User-level overrides beat role-level grants. The default is deny. The full algorithm is in the RBAC doc. | R0 |
| FR-RBAC-007 | Record-level rules (ownership/relationship policies, such as "faculty sees students of sections they teach" or "guardian sees linked students only") MUST be enforced in the query layer, not post-filtered. | R0 |
| FR-RBAC-008 | Effective access = entitlement ∧ module-enabled ∧ RBAC ∧ scope ∧ record policy. It is evaluated on the server for every request. | R0 |
| FR-RBAC-009 | The UI MUST receive an effective-permissions document so it can render dynamic navigation. UI hiding is cosmetic only. | R0 |
| FR-RBAC-010 | All role, permission and assignment changes MUST be audited with before/after values. | R0 |
| FR-RBAC-011 | Separation of duties: tenants MAY declare conflicting permission pairs (for example `fees.concession.create` and `fees.concession.approve`). The system prevents one user from approving their own request. | R2 |

### 2.5 Subscription & entitlements (FR-SUB)
Detailed in `06-subscription-entitlement-architecture.md`.

| ID | Requirement | Release |
|---|---|---|
| FR-SUB-001 | Plans, prices, currencies, billing periods, trial durations, limits and module bundles MUST be data, editable by Super Admin, and versioned. Existing subscribers keep their plan version until migrated. | R0 |
| FR-SUB-002 | Supported lifecycle: trial → active → past_due → grace → suspended → (reactivated \| cancelled → archived). Upgrade, downgrade (effective at period end by default), renewal and cancellation. | R0 |
| FR-SUB-003 | Entitlements MUST be resolved centrally (plan version + add-ons + overrides) and cached per tenant. They are enforced on every API call to a module/feature, and at every quota-consuming action. | R0 |
| FR-SUB-004 | Hard limits (campuses, users, students, faculty, storage, API calls, notifications) MUST block creation beyond the limit with a clear error code (`ENTITLEMENT_LIMIT_REACHED`). Soft limits trigger warnings at 80% / 100%. | R0 |
| FR-SUB-005 | Downgrade or module removal MUST NOT delete data. Data becomes read-only (if the plan allows viewing) or hidden, and is preserved. | R0 |
| FR-SUB-006 | Invoices for the subscription MUST be generated with sequential numbering, tax lines and PDF output. Online payment and manual payment recording are supported. | R1 |
| FR-SUB-007 | Suspension MUST put the tenant in read-only mode. Payments and data export remain possible so the tenant is never locked out of its own records. | R0 |

### 2.6 Module management (FR-MOD)

| ID | Requirement | Release |
|---|---|---|
| FR-MOD-001 | Each module MUST declare a manifest: code, version, dependencies, permissions, features, settings schema, events published/consumed, navigation entries. | R0 |
| FR-MOD-002 | Enabling a module MUST verify that the dependencies are enabled and entitled, and run the module's tenant-initialization hook (seed defaults). | R0 |
| FR-MOD-003 | Disabling a module MUST be blocked if enabled modules depend on it (or it must cascade with confirmation). It never deletes data. APIs return `MODULE_DISABLED` (HTTP 403). | R0 |
| FR-MOD-004 | Modules MAY be enabled per campus within an institute that has the module entitled. | R1 |
| FR-MOD-005 | Modules MUST interact only through each other's public service interfaces or domain events. This is enforced by an import-boundary linter in CI. | R0 |

### 2.7 Configuration engine (FR-CFG)

| ID | Requirement | Release |
|---|---|---|
| FR-CFG-001 | Settings MUST be declared by modules as typed definitions (key, JSON Schema, default, allowed scopes: platform / institute / campus, sensitivity). | R0 |
| FR-CFG-002 | Resolution order: campus override → institute value → plan default → platform default → definition default. Institute admins can **lock** a key to prevent campus override. | R0 |
| FR-CFG-003 | Every change creates an immutable new version (who, when, why, old/new). Values MAY have `effective_from` dates, for example for a new grading policy from the next academic year. | R0 |
| FR-CFG-004 | Configurable domains include, at minimum, those in brief §9: academic year/sessions, semester structure, grading scheme, attendance rules and thresholds, fee categories, installments, late fees, exam policies, promotion rules, leave policies, holiday calendars, timetable structure, approval workflows, notification preferences, document/certificate templates, numbering sequences, date/time formats, currency, language and time zone. | R0–R2 |
| FR-CFG-005 | Approval workflows MUST be configurable as ordered steps (role- or user-based approvers, scope-aware, with conditions such as amount > X, escalation SLAs and delegation). | R1 |
| FR-CFG-006 | Numbering sequences MUST be configurable by pattern (for example `{CAMPUS}/{AY}/ADM/{SEQ:5}`) per tenant/campus/year. They are gap-free where legally required (receipts, invoices), using row-locked counters. | R1 |
| FR-CFG-007 | Institute templates (K-12, College, Coaching, Training) MUST pre-populate configuration on onboarding. | R1 |

### 2.8 Audit (FR-AUD)

| ID | Requirement | Release |
|---|---|---|
| FR-AUD-001 | All create/update/delete/state-transition operations on business entities, all permission changes, auth events and exports MUST write an audit record: tenant, campus, actor (user + membership + impersonator if any), action, entity type/id, changed fields (before/after, with sensitive fields masked), request id, IP, user agent and timestamp. | R0 |
| FR-AUD-002 | The audit log MUST be append-only (no UPDATE/DELETE grants for the app role) and partitioned by month. It SHOULD be hash-chained per tenant for tamper evidence. | R0 |
| FR-AUD-003 | Tenant admins MUST be able to search their own tenant's audit log. Platform admins can search across tenants. | R0 |
| FR-AUD-004 | Audit retention is configurable by plan (default 7 years for financial entities, 2 years for general). | R1 |

---

## 3. Functional requirements — ERP modules (summary)

The detailed functional specification for each module is written as a **Module Spec** at the start of that module's phase (template in `adr/ADR-000-template.md`, section "Module Spec"). The table below lists the minimum capabilities each module must satisfy for acceptance.

| # | Module | Key capabilities (MUST) | Scope level |
|---|---|---|---|
| 1 | Dashboard & Analytics | Role-aware widget dashboards; widget registry contributed by modules; KPI cards; drill-down respecting scope | Inst/Campus/Self |
| 2 | Institute Mgmt | Profile, legal entities, branding, domains, institute templates, module enablement view | Institute |
| 3 | Campus Mgmt | CRUD campuses, addresses, geo, campus admins, campus policies/overrides, campus status | Campus |
| 4 | Department Mgmt | Hierarchical org units (faculty/school → department → sub-unit), HOD assignment, academic vs administrative units | Inst/Campus |
| 5 | Academic Mgmt | Academic years, terms/semesters, programs, curriculum versions, courses/subjects, credits, classes/grades, sections/batches, subject offerings, academic calendar | Inst/Campus |
| 6 | Admission & Enrollment | Enquiry/lead capture, configurable application forms, application workflow, document verification, entrance test link, offer, fee-on-admission, enrollment, roll-number generation, seat matrix/quotas | Campus |
| 7 | Student Information | 360° profile, guardians, enrollment history, transfers (section/program/campus), promotion, status (active/alumni/withdrawn/suspended), custom fields, ID cards | Campus |
| 8 | Faculty Mgmt | Profile, qualifications, multi-campus allocation, subject competencies, workload, teaching assignments | Inst/Campus |
| 9 | Staff Mgmt | Non-teaching staff records, designations, reporting lines, employment history, documents | Inst/Campus |
| 10 | Timetable | Period/slot structures, rooms, constraints, manual + assisted generation, clash detection (faculty/room/section), substitutions, publication | Campus |
| 11 | Student Attendance | Daily / per-period / per-session modes, bulk + QR + mobile marking, offline marking, late/excused codes, threshold alerts, condonation workflow, eligibility calculation | Campus |
| 12 | Faculty & Staff Attendance | Check-in/out (manual, mobile geo-fenced, biometric device integration), shifts, regularization requests | Campus |
| 13 | Leave Mgmt | Leave types and policies (accrual, carry-forward), applications for staff and students, approval workflows, balance ledger, calendar | Inst/Campus |
| 14 | Fee & Finance | Fee heads/categories, fee structures per program/class/quota, installments, concessions/scholarships, fines/late fees, invoices, online payments (gateway abstraction), offline receipts, refunds, credit notes, dues, reconciliation, ledger export | Campus |
| 15 | Examination | Exam types/schemes, schedules, hall/seating plans, invigilation, hall tickets, eligibility (attendance/fees), marks entry with moderation, re-evaluation | Inst/Campus |
| 16 | Results & Grades | Grading schemes (marks, letter, GPA/CGPA, CCE-style), result computation engine, moderation, publication workflow, report cards/transcripts, promotion decisions | Inst/Campus |
| 17 | LMS | Courses-content tree, lessons (video/doc/link/SCORM later), discussions, progress tracking, live-class links | Section/Subject |
| 18 | Assignments & Assessments | Assignments with submissions (file/text), rubrics, online quizzes (question bank, randomization, auto-grading), plagiarism hook, grade sync to results | Section/Subject |
| 19 | Library | Catalog (ISBN/MARC-lite), copies, circulation, reservations, fines (to fees), barcode/QR, e-resources | Campus |
| 20 | Inventory & Assets | Item master, stores, stock ledger, issues/returns, asset register, depreciation, maintenance, audits | Campus |
| 21 | Transport | Routes, stops, vehicles, drivers, student allocation, transport fees (to fees), GPS integration hook, trip attendance | Campus |
| 22 | Hostel | Blocks/rooms/beds, allocation, hostel fees, mess, visitor log, in/out register, hostel attendance | Campus |
| 23 | Communication | Notification engine (in-app, push, email, SMS, WhatsApp via providers), templates, audience builder (scope-aware), announcements, circulars, 1:1 messaging (policy-controlled), delivery tracking, quiet hours, quotas | All |
| 24 | Document Mgmt | Tenant-scoped file store, folders, entity attachments, versioning, virus scan, retention labels, signed URLs | All |
| 25 | Certificates | Template designer (merge fields), issuance (bonafide, transfer, character, completion), approval, serial numbers, QR verification page | Campus |
| 26 | Helpdesk | Tickets/complaints, categories, SLAs, assignment, anonymous grievances (policy), escalation | Campus |
| 27 | Events | Event calendar, registrations, venues, participants, attendance, gallery | Campus |
| 28 | Placement | Companies, drives, eligibility rules, applications, rounds, offers, statistics | Inst/Campus |
| 29 | Alumni | Alumni conversion from graduated students, directory (consent-based), events, donations hook | Institute |
| 30 | Expense & Procurement | Budgets, purchase requests, approvals, vendors, POs, GRN, vendor bills, expense claims, payments recording | Inst/Campus |
| 31 | Reports & BI | Report catalog (per module), parameterized reports, async exports (CSV/XLSX/PDF), scheduled reports, saved filters, advanced BI (pivot / custom report builder, Pro) | All |
| 32 | User & Access | Users, memberships, roles, assignments, overrides, invitation flows, access reviews | Inst |
| 33 | Audit & Sys Admin | Audit search, login history, security events, data export jobs, privacy requests | Inst/Platform |
| 34 | Subscription & Billing | Tenant-facing: current plan, usage vs limits, invoices, payment, upgrade request | Inst |

---

## 4. Non-functional requirements

### 4.1 Performance & scalability (NFR-PERF)

| ID | Requirement |
|---|---|
| NFR-PERF-001 | P95 latency: reads < 300 ms, writes < 500 ms, at 10k concurrent active users. P99 < 1.5 s. |
| NFR-PERF-002 | Lists MUST be paginated (cursor-based for large/append-heavy collections). The maximum page size is 200. |
| NFR-PERF-003 | Reports/exports over 5 s MUST run asynchronously with progress and notification. |
| NFR-PERF-004 | Bulk operations (attendance for a 60-student section, marks entry for a section) MUST complete in < 1 s server time. |
| NFR-PERF-005 | The architecture MUST scale horizontally (stateless app servers, worker pools) to 1,000+ tenants and 2M+ students on the shared tier. |
| NFR-PERF-006 | Noisy-neighbour protection: per-tenant rate limits, per-tenant job queue fairness and per-tenant concurrency caps on heavy jobs. |

### 4.2 Availability & resilience (NFR-AVL)

| ID | Requirement |
|---|---|
| NFR-AVL-001 | Monthly availability ≥ 99.9% (shared tier) and ≥ 99.95% (enterprise dedicated, contractually). |
| NFR-AVL-002 | RPO ≤ 15 minutes (PITR with WAL archiving). RTO ≤ 4 hours for a regional disaster, ≤ 30 minutes for an instance failure. |
| NFR-AVL-003 | Deployments MUST be zero-downtime (rolling, expand/contract migrations). |
| NFR-AVL-004 | Restore drills MUST run quarterly. Single-tenant point-in-time logical restore MUST be possible. |

### 4.3 Security (NFR-SEC)
See `03-multi-tenant-architecture.md` §7. Key items: OWASP ASVS Level 2 compliance target; TLS 1.2+ everywhere, HSTS; encryption at rest (storage-level) plus field-level encryption for designated sensitive fields (government IDs, health notes, bank details); secrets in a vault/KMS; dependency and container scanning; annual third-party penetration test before GA and yearly after.

### 4.4 Privacy & compliance (NFR-PRV)

| ID | Requirement |
|---|---|
| NFR-PRV-001 | Data minimization: only fields the configured forms actually need are collected. Sensitive-field classification is declared per model field. |
| NFR-PRV-002 | Consent records (guardian consent for minors, communication consent) MUST be stored with version, timestamp and channel. |
| NFR-PRV-003 | Data subject requests (access/export, correction, erasure where legally allowed) MUST be supported with a workflow, honouring legal holds on academic/financial records. |
| NFR-PRV-004 | Retention policies per record class are configurable per jurisdiction pack. The purge/anonymization jobs are audited. |
| NFR-PRV-005 | Jurisdiction packs (for example India DPDP Act 2023, EU/UK GDPR, US FERPA/COPPA) are applied per tenant as configuration. The applicable jurisdictions must be confirmed by the business (open decision). |

### 4.5 Usability & accessibility (NFR-UX)
WCAG 2.2 AA; responsive from 360 px; full keyboard navigation; i18n with RTL readiness; tenant branding with automatic contrast validation; maximum 3 clicks to the top 10 tasks per persona.

### 4.6 Maintainability (NFR-MNT)
Test coverage ≥ 85% on domain/service layers and 100% of permission-guarded endpoints in isolation tests; typed Python (mypy strict on new modules); OpenAPI contract generated from code and diff-checked in CI; ADRs for all significant decisions.

### 4.7 Observability (NFR-OBS)
Structured JSON logs with `request_id`, `tenant_id`, `user_id` (no PII payloads); OpenTelemetry traces; RED metrics per endpoint and per tenant; alerting on SLO burn rates.

---

## 5. External interfaces

| Interface | Protocol | Notes |
|---|---|---|
| Web client | HTTPS REST `/api/v1` | Cookie session (httpOnly) + CSRF |
| Mobile clients | HTTPS REST `/api/v1` | Bearer tokens, device binding, push token registration |
| Payment gateways | Provider SDK/REST + signed webhooks | Adapter pattern; webhooks verified, idempotent; per-tenant merchant accounts |
| SMS / WhatsApp / Email | Provider REST | Adapter pattern; per-tenant sender IDs / domains (SPF/DKIM verification) |
| Push | FCM / APNs | Via a provider abstraction |
| SSO | SAML 2.0 / OIDC | R4, per tenant |
| Biometric attendance devices | Vendor push/pull APIs | Adapter, device registered to a campus |
| Accounting export | CSV/XLSX/API | Journal export mappings per tenant |
| Public API / webhooks | REST + HMAC-signed webhooks | R4, API keys scoped to tenant and permissions |

## 6. Constraints
- Backend: Python 3.12+, Django 5.x, Django REST Framework. Database: PostgreSQL 16+. Cache/broker: Redis 7. Jobs: Celery.
- Web: Next.js (App Router), React, TypeScript, Tailwind CSS.
- Mobile: React Native (Expo, TypeScript). See ADR-003 for why we chose this instead of "React Native with Flutter".
- Containers: Docker. Edge: Nginx (or a managed ingress) + CDN.

## 7. Traceability
Each FR/NFR ID is referenced from test cases (pytest markers such as `@pytest.mark.req("FR-TEN-002")`) and from API endpoint docs. A CI job produces the requirement → test coverage report.
