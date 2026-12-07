# YADUNEX — Product Requirements Document (PRD)

| Field | Value |
|---|---|
| Document | PRD — Deliverable #1 |
| Version | 0.1 (Draft for technical review) |
| Status | Proposed |
| Date | 2026-12-02 |

---

## 1. Product summary

YADUNEX is a **multi-tenant, subscription-based Educational ERP SaaS platform**. A single centrally operated platform serves many independent educational institutions (tenants). Each tenant runs its own academic, administrative and financial operations across one or more campuses. The platform operator provides shared infrastructure, security, billing and governance.

YADUNEX is a **product**, not a project for one institute. The test for every design decision: *can we onboard institute #500 by configuring it, without changing source code?*

## 2. Problem statement

Educational institutions today typically:

1. Run fragmented tools (spreadsheets, a standalone fee app, a separate LMS, WhatsApp groups) with no single source of truth.
2. Buy single-tenant ERPs that are expensive to customise, upgrade and host, and that assume one campus.
3. Cannot consolidate reporting across campuses or departments.
4. Cannot give students, guardians and faculty a consistent, mobile-first experience.
5. Struggle with audit, data-protection and record-retention obligations.

Vendors serving this market have their own problem: every new customer turns into a custom fork. YADUNEX fixes this with **configuration over customisation**.

## 3. Target market and segments

| Segment | Typical size | Key needs | Structural traits |
|---|---|---|---|
| K-12 schools | 300–5,000 students | Fees, attendance, guardian communication, report cards, transport | Class → Section, academic year, term exams, guardians are central |
| Colleges / universities | 1,000–30,000 | Programs, semesters, credits, CGPA, exams, placement, hostel | Faculty → Department → Program → Semester, credit system |
| Coaching institutes | 100–20,000 | Batches, short courses, high-volume fees/installments, tests, LMS | Batch-based, rolling admissions, many campuses/franchises |
| Training / vocational / technical | 50–5,000 | Short courses, certificates, placement, attendance-linked eligibility | Course-cohort based, certification-driven |
| Professional education centres | 50–3,000 | Modules, assessments, certificates, alumni | Modular programs |

**Initial beachhead (recommended):** multi-campus schools and coaching institutes. They have the most acute fee/attendance/communication pain and the shortest sales cycles. The data model still supports colleges from day one (see the academic structure model in `07-database-erd.md`).

## 4. Personas

| Persona | Scope | Primary jobs | Primary surface |
|---|---|---|---|
| Platform Super Admin (operator staff) | Whole platform | Onboard tenants, manage plans, monitor health, support | Web (separate admin console) |
| Platform Support / Billing (operator staff) | Whole platform, restricted | Billing, support impersonation (audited), usage | Web admin console |
| Institute Admin | One institute (all campuses) | Configure institute, modules, roles, policies | Web |
| Director / Principal | Institute or campus | Monitor KPIs, approve, oversee | Web + mobile |
| Campus Admin | One campus | Day-to-day campus operations | Web |
| Coordinator | Campus / department / program | Timetables, academic coordination, attendance oversight | Web |
| Finance Manager / Accountant | Institute or campus | Fee structures, collections, concessions, expenses, reconciliation | Web |
| Examination Controller | Institute or campus | Exam schedules, marks entry control, results publication | Web |
| Inventory Manager | Campus | Assets, stock, procurement | Web |
| Faculty | Assigned sections/subjects | Attendance, assignments, marks, LMS content, leave | Mobile-first + web |
| Student | Self | Timetable, attendance, assignments, results, fees, LMS | Mobile-first + web |
| Guardian | Linked students | Fees, attendance, results, communication, consent | Mobile-first |

## 5. Product principles

1. **Multi-tenant from the first migration.** Tenant isolation is a property of the platform. Developers do not have to remember it per feature.
2. **Configuration over code.** Academic structures, grading, fee rules, workflows, numbering and templates are data, not code.
3. **Entitlements ≠ permissions.** The subscription decides what the *institute* can use. RBAC decides what a *user* can do inside that.
4. **One API, many clients.** Web and mobile use the same versioned API contract.
5. **History is sacred.** Academic and financial records are never hard-deleted by routine operations. Disabling a module hides it; it never destroys data.
6. **Modular monolith first.** We keep strict internal module boundaries and extract services only when scale proves it necessary.
7. **Secure by default.** Deny by default, every action is audited, and nothing the client says about tenant context is trusted.
8. **Mobile-first for students, guardians and faculty. Data-dense web for administrators.**

## 6. Goals and non-goals

### 6.1 Goals (v1.0 commercial release)

- G1: Onboard a new institute (registration → approval → configured → first login) in **< 1 business day** with no engineering involvement.
- G2: Support **1,000 tenants / 2M student records / 10k concurrent users** on the shared deployment without architectural change.
- G3: Zero cross-tenant data exposure, verified by automated isolation tests on **100% of tenant-scoped endpoints**.
- G4: End-to-end academic flow (admission → enrollment → timetable → attendance → exams → results → promotion) and financial flow (fee structure → invoice → payment → receipt → reconciliation → reports).
- G5: Web, Android and iOS clients on one API.

### 6.2 Non-goals (v1.0)

- Full general-ledger accounting (we integrate with accounting systems and export journals; we do not replace Tally, Zoho Books, QuickBooks and similar).
- Full payroll engine with statutory compliance. HR/staff records and leave are in scope; payroll is a later module or an integration.
- Video-conferencing infrastructure. We integrate (Zoom, Google Meet, Microsoft Teams links) rather than build it.
- A per-customer source-code fork. This is explicitly prohibited.
- Microservices at launch.

## 7. Scope: the 34 functional modules

> **SUPERSEDED (2026-12-07) by DEC-022 / ADR-017.** Product scope is `CLAUDE.md` §3. Modules 19–22 (library, inventory, transport, hostel), 26–30 (helpdesk, events, placement, alumni, procurement) are a future backlog, not commitments. MVP scope: `docs/project/mvp-scope.md`.

Modules are grouped into **tiers**. Tiers drive the build order and the default plan packaging. All prices and plan contents are configurable data. The table below only shows the defaults.

| # | Module | Code | Tier | Default plan availability |
|---|---|---|---|---|
| 1 | Dashboard & Analytics | `dashboard` | Core | All |
| 2 | Institute Management | `institute` | Core (platform) | All |
| 3 | Campus Management | `campus` | Core | All (campus count limited by plan) |
| 4 | Department Management | `department` | Core | All |
| 5 | Academic Management | `academics` | Core | All |
| 6 | Admission & Enrollment | `admissions` | Core | All |
| 7 | Student Information | `students` | Core | All |
| 8 | Faculty Management | `faculty` | Core | All |
| 9 | Staff Management | `staff` | Standard | Standard+ |
| 10 | Timetable & Scheduling | `timetable` | Standard | Standard+ |
| 11 | Student Attendance | `attendance` | Core | All |
| 12 | Faculty & Staff Attendance | `hr_attendance` | Standard | Standard+ |
| 13 | Leave Management | `leave` | Standard | Standard+ |
| 14 | Fee & Financial Management | `fees` | Core | All |
| 15 | Examination Management | `exams` | Standard | Standard+ |
| 16 | Result & Grade Management | `results` | Standard | Standard+ |
| 17 | Learning Management System | `lms` | Professional | Professional+ |
| 18 | Assignments & Assessments | `assessments` | Standard | Standard+ |
| 19 | Library | `library` | Professional | Professional+ |
| 20 | Inventory & Assets | `inventory` | Professional | Professional+ |
| 21 | Transport | `transport` | Professional | Professional+ / add-on |
| 22 | Hostel | `hostel` | Professional | Professional+ / add-on |
| 23 | Communication & Notifications | `comms` | Core | All (message quotas by plan) |
| 24 | Document Management | `documents` | Core | All (storage quota by plan) |
| 25 | Certificate Management | `certificates` | Standard | Standard+ |
| 26 | Helpdesk & Complaints | `helpdesk` | Professional | Professional+ |
| 27 | Event Management | `events` | Professional | Professional+ |
| 28 | Placement | `placement` | Enterprise | Enterprise / add-on |
| 29 | Alumni | `alumni` | Enterprise | Enterprise / add-on |
| 30 | Expense & Procurement | `procurement` | Professional | Professional+ |
| 31 | Reports & BI | `reports` | Core (basic) / Pro (advanced) | Tiered features |
| 32 | User & Access Management | `iam` | Platform | All |
| 33 | Audit & System Administration | `audit` | Platform | All (retention by plan) |
| 34 | Subscription & Billing | `billing` | Platform | All |

## 8. Release plan (summary)

Full detail is in `12-development-roadmap.md`.

| Release | Content | Purpose |
|---|---|---|
| R0 — Foundation | Platform admin, identity, tenancy, RBAC, config, audit, subscription/entitlements, institute/campus/department | Prove isolation, RBAC and entitlements before any domain feature |
| R1 — Pilot MVP | Academics, admissions, students, guardians, faculty, attendance, fees (+ payment gateway), comms, documents, basic reports, web + mobile (student/guardian/faculty) | First 3–5 pilot institutes |
| R2 — Academic complete | Timetable, exams, results, assessments, certificates, leave, staff, HR attendance | Schools & colleges full cycle |
| R3 — Extended ERP | LMS, library, inventory, transport, hostel, helpdesk, events, procurement, advanced BI | Professional/Enterprise plans |
| R4 — Enterprise | Placement, alumni, dedicated-DB tenants, SSO (SAML/OIDC), data residency, public API & webhooks | Enterprise sales |

## 9. Success metrics

| Metric | Target (12 months post-GA) |
|---|---|
| Time-to-onboard a new institute | < 1 business day (median) |
| Weekly active users / provisioned users | ≥ 60% |
| Guardian mobile-app adoption (K-12) | ≥ 50% of guardians |
| Online fee collection share | ≥ 40% of fee value |
| Cross-tenant data incidents | 0 |
| Platform availability | ≥ 99.9% monthly |
| P95 API latency (read) | < 300 ms |
| Customer-specific code branches | 0 |
| Gross revenue retention | ≥ 90% |

## 10. Commercial model

- Subscription plans (Free Trial, Basic, Standard, Professional, Enterprise, Custom Enterprise). All are **data-defined**: price, currency, billing frequency, limits and modules (see `06-subscription-entitlement-architecture.md`).
- Pricing dimensions supported: flat per institute, per active student, per campus, plus add-on modules and usage overages (SMS/WhatsApp, storage).
- Deployment models: shared cloud (default), dedicated database (enterprise), dedicated stack / private cloud (custom enterprise).

## 11. Key assumptions

| ID | Assumption | Impact if wrong |
|---|---|---|
| A1 | Primary launch market is unspecified. The design must support multi-currency, multi-language, multi-timezone and pluggable tax/payment providers. | Localization and compliance scope |

| A2 | The mobile stack is React Native (see ADR-003; the brief said "React Native with Flutter"). | Mobile team composition |
| A3 | The initial deployment is a single cloud region. Data residency comes later via regional stacks. | Enterprise deals in regulated regions |
| A4 | Payroll and full GL accounting are out of scope for v1. | Finance module scope |
| A5 | One person = one global login identity. Tenant-specific profiles are separate per institute. | Identity model |

> **Resolved 2026-12-07:** A1 by DEC-010 / ADR-016 (India, Maharashtra first); A2 by DEC-017 / ADR-003 (React Native with Expo).

## 12. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Cross-tenant data leak | Low | Critical | Defense in depth: ORM scoping, PostgreSQL RLS, composite tenant FKs, automated isolation tests on every endpoint, tenant-prefixed storage keys, tenant-keyed caches |
| Scope explosion (34 modules) | High | High | Tiered releases, a strict MVP, a module framework so each module costs less to build |
| Over-configurability makes the product hard to use | Medium | High | Opinionated defaults per segment ("institute templates": K-12, College, Coaching), progressive disclosure in settings |
| Performance at scale in shared DB | Medium | High | Tenant-leading indexes, partitioning of high-volume tables (attendance, audit, notifications), read replicas, dedicated-DB tier |
| Regulatory variance across jurisdictions | Medium | High | Privacy engine (consent, retention, DSR) as platform capability; jurisdiction packs as configuration |
| Mobile offline sync conflicts | Medium | Medium | Offline limited to well-defined idempotent operations (attendance, drafts) with server-authoritative conflict rules |

## 13. Open product decisions (need stakeholder input)

See `00-REVIEW-SUMMARY.md` §3 for the consolidated list requiring sign-off.
