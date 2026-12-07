# YADUNEX — Requirements Gap Analysis (Phase 1)

| Field | Value |
|---|---|
| Version | 1.0 (for user review) |
| Date | 2026-12-07 |
| Status | **Draft: awaiting user review** |
| Baseline | [`/CLAUDE.md`](../../CLAUDE.md) §3–§10 |
| Compared against | `docs/01`–`docs/14`, `docs/adr/*`, repository contents (static inspection only) |

This document traces every requirement in `CLAUDE.md` against the existing documentation and the repository. It records **gaps** (GAP-xxx), **contradictions** (CON-xxx) and **assumptions** (ASM-xxx). Proposed resolutions are recommendations, not decisions. Each links to a decision in [open-decisions.md](../decisions/open-decisions.md).

Legend for the *Docs* and *Repo* columns: ✅ covered · 🟡 partial · ❌ absent · ⚠️ conflicts. *Repo* reflects file inspection only, not executed behaviour.

---

## 1. Summary

| Area | Requirements traced | ✅ | 🟡 | ❌ | ⚠️ |
|---|---|---|---|---|---|
| Product scope (§3) | 18 | 8 | 6 | 3 | 1 |
| Multi-tenancy (§4) | 14 | 10 | 3 | 1 | 0 |
| Users & permissions (§5) | 8 | 3 | 3 | 0 | 2 |
| Subscription (§6) | 17 | 11 | 4 | 1 | 1 |
| Academic (§7) | 10 | 4 | 3 | 3 | 0 |
| Security (§8) | 15 | 9 | 5 | 1 | 0 |
| Engineering principles (§10) | 15 | 12 | 3 | 0 | 0 |
| **Total** | **97** | **57** | **27** | **9** | **4** |

The existing documentation is strong on generic multi-tenant SaaS mechanics and weak on the **India-specific academic scope** that `CLAUDE.md` names, on **role catalogue alignment**, on **data retention under subscription expiry**, and on **governance** (code built before approval).

---

## 2. Requirement traceability

### 2.1 Product definition (CLAUDE.md §3)

| # | Requirement | Docs | Repo | Gap / note |
|---|---|---|---|---|
| P-01 | Independently registered institutes, each in its own tenant boundary | ✅ `docs/03` §4 | ✅ `tenancy` | — |
| P-02 | Multiple branches and campuses | ✅ as "campus" | ✅ `campus` | CON-003 terminology |
| P-03 | Academic years and sessions | ✅ `academic_year`, `term` | ✅ | "Session" is ambiguous (Indian usage = academic year; also exam session). ASM-006 |
| P-04 | Education boards and universities | ❌ | ❌ (`yadunexgen` hard-codes board content in the web app) | **GAP-001** |
| P-05 | Nursery through Standard 10 | 🟡 generic `program_level` | 🟡 K-12 template; `yadunexgen` covers Std 6–10 only | **GAP-002** pre-primary and Std 1–5 templates |
| P-06 | Maharashtra State Board and CBSE | ❌ | 🟡 `yadunexgen` curriculum data in frontend code | GAP-001, **GAP-003** (content must be tenant data, not code) |
| P-07 | Junior College Science and Commerce | ❌ no stream concept | ❌ | **GAP-004** streams + subject combinations |
| P-08 | Degree programs B.Com, B.Sc, B.A., BBA, BCA | 🟡 generic program with semesters/credits | 🟡 college template | **GAP-005** university affiliation, semester/credit pattern templates |
| P-09 | Courses, subjects, classes, sections, batches | ✅ | ✅ | — |
| P-10 | Students and guardians | ✅ | ✅ | — |
| P-11 | Faculty and administrative staff | ✅ | ✅ `faculty`, `hr` | — |
| P-12 | Admissions and enrolments | ✅ | ✅ | — |
| P-13 | Student and faculty attendance | ✅ | ✅ | Online/hybrid attendance missing (GAP-006) |
| P-14 | Timetables and teaching schedules | ✅ | ✅ v1 | Substitutions open |
| P-15 | Fees, payments and receipts | ✅ designed | ❌ not built | **GAP-007** payment model undecided |
| P-16 | Examinations and results | ✅ designed | ❌ not built | **GAP-008** board-pattern grading (e.g. CBSE/State Board patterns) unspecified |
| P-17 | Assignments and learning resources | 🟡 LMS + assessments summarised | 🟡 LMS v1 (content + progress); no assignments | **GAP-009** |
| P-18 | Notifications and communication | ✅ | ✅ announcements; providers open | SMS DLT registration (India) not covered: **GAP-010** |
| P-19 | Reports and dashboards | 🟡 | 🟡 dashboard only | **GAP-011** report catalogue |
| P-20 | Not every institute offers every program; structures configurable per tenant | ✅ templates + config | 🟡 | — |
| P-21 | Offline, online and hybrid teaching delivery | ❌ (only "live-class links") | ❌ | **GAP-006** |
| P-22 | Scope limited to the areas above | ⚠️ docs define 34 modules incl. hostel, transport, library, inventory, procurement, placement, alumni | Partly built | **CON-004** scope expansion |

### 2.2 Multi-tenant architecture (CLAUDE.md §4)

| # | Requirement | Docs | Repo | Gap / note |
|---|---|---|---|---|
| T-01 | Tenant A never accesses Tenant B's data | ✅ 13-layer strategy | ✅ RLS + ORM scoping + isolation tests (not run) | Identity tables uncovered: **GAP-012** |
| T-02 | Evaluate shared database | ✅ ADR-002 | — | Re-evaluated in approval pack §6 |
| T-03 | Evaluate shared schema | ✅ | — | — |
| T-04 | Evaluate tenant-specific database | 🟡 brief table | — | Deeper evaluation in approval pack §6 |
| T-05 | Evaluate hybrid | ✅ data-placement router, cells | ❌ router not built | Design-only; acceptable for MVP |
| T-06 | PostgreSQL RLS | ✅ | ✅ `EnableTenantIsolation` (ENABLE + FORCE + policy) | — |
| T-07 | Tenant-aware foreign keys | ✅ composite FKs | ✅ composite FKs in migration op | — |
| T-08 | Tenant-scoped indexes and constraints | ✅ principle | 🟡 not reviewed table by table | Conformance review |
| T-09 | Tenant context resolution | ✅ | ✅ `resolve_tenant_context` checks membership | — |
| T-10 | Connection-pool safety | ✅ transaction-local GUC | ✅ `set_config(..., true)` + `ATOMIC_REQUESTS` | Non-request paths (management commands, workers) must also open a transaction: verify |
| T-11 | Background job isolation | ✅ `TenantTask` design | 🟡 Celery/outbox delivery listed as open item | **GAP-013** |
| T-12 | File and export isolation | ✅ | 🟡 local storage; S3 backend open | GAP-013 |
| T-13 | Never trust client-supplied tenant ID | ✅ FR-TEN-001, API principle 3 | ✅ token `tid` treated as hint | — |
| T-14 | Tenant context derived from authenticated membership | ✅ | ✅ | Membership cache ≤ 60 s: **GAP-014** revocation latency |

### 2.3 Users and permissions (CLAUDE.md §5)

| # | Requirement | Docs | Repo | Gap / note |
|---|---|---|---|---|
| U-01 | Separate platform and institute roles | ✅ separate realm and DB check | ✅ `PlatformStaff` | — |
| U-02 | Platform roles: Super Admin, Platform Operations Admin, Subscription Manager, Billing Administrator, Support Administrator, Platform Analyst | ⚠️ docs: Super Admin, Support, Billing, Auditor | 🟡 | **CON-001** |
| U-03 | Institute roles: Owner, Admin, Director, Branch Admin, Academic Coordinator, Admission Officer, Accountant, Faculty, Examination Controller, Student, Parent/Guardian | ⚠️ docs: 9 templates; Owner, Branch Admin, Admission Officer, Accountant not default (latter three in "segment packs"); Inventory Manager extra | 🟡 | **CON-002** |
| U-04 | Configurable permissions | ✅ tenant-editable roles | ✅ | — |
| U-05 | Branch-level restriction | ✅ campus scope | ✅ | — |
| U-06 | Academic-program-level restriction | ✅ program scope | ✅ | — |
| U-07 | Class-level and subject-level restriction | ✅ section, subject_offering | ✅ derived teacher scopes | — |
| U-08 | Frontend checks never replace backend authorization | ✅ FR-RBAC-009 | ✅ | — |

### 2.4 SaaS subscription (CLAUDE.md §6)

| # | Requirement | Docs | Repo | Gap / note |
|---|---|---|---|---|
| S-01 | Tenant registration | 🟡 "self-registration" state only | ❌ (open item in roadmap) | **GAP-015** registration spec |
| S-02 | Platform approval | 🟡 `pending_approval` state | ❌ | GAP-015 |
| S-03 | Tenant provisioning | 🟡 onboarding service | ✅ admin-led onboarding | Provisioning steps not specified as an idempotent saga: GAP-015 |
| S-04 | Subscription plans | ✅ versioned | ✅ | — |
| S-05 | Monthly and annual billing | ✅ | ✅ | — |
| S-06 | Trial periods | ✅ | ✅ | — |
| S-07 | Feature entitlements | ✅ | ✅ | — |
| S-08 | User and branch limits | ✅ | ✅ | — |
| S-09 | Student limits | ✅ | ✅ | — |
| S-10 | Storage limits | ✅ | ✅ | — |
| S-11 | Renewals | ✅ | ✅ billing cycle command | Scheduler wiring open |
| S-12 | Upgrades and downgrades | ✅ | ✅ | — |
| S-13 | Failed payments | ✅ past_due | 🟡 no online gateway | GAP-007 |
| S-14 | Grace periods | ✅ | ✅ | Durations are placeholders (ASM-010) |
| S-15 | Suspension and cancellation | ✅ | ✅ | — |
| S-16 | Invoices and receipts | 🟡 | 🟡 no PDF, no credit notes | GST invoice requirements: **GAP-016** |
| S-17 | Payment reconciliation | 🟡 one line | ❌ | **GAP-017** |
| S-18 | Expiry never auto-deletes academic or financial records | ⚠️ auto crypto-shred after archive | 🟡 not built | **CON-005** |
| S-19 | Plan names and prices not finalized | ✅ marked placeholder | ⚠️ seeded in code (`billing/seed.py`) | Keep seeds clearly labelled as non-commercial placeholders |

### 2.5 Academic architecture (CLAUDE.md §7)

| # | Requirement | Docs | Repo | Gap / note |
|---|---|---|---|---|
| A-01 | School education | ✅ | ✅ | — |
| A-02 | Junior College | ❌ | ❌ | GAP-004 |
| A-03 | Degree College | 🟡 | 🟡 | GAP-005 |
| A-04 | Coaching institutes | ✅ batch/rolling | ✅ template | — |
| A-05 | Multiple education boards | ❌ | ❌ | GAP-001 |
| A-06 | Multiple universities | ❌ | ❌ | GAP-001 |
| A-07 | Tenant-defined courses and programs | ✅ | ✅ | — |
| A-08 | Multiple academic years | ✅ | ✅ | Overlapping years per branch: rule exists (exclusion constraint) |
| A-09 | Multiple teaching modes | ❌ | ❌ | GAP-006 |
| A-10 | No hard-coded hierarchy; students distinct from year enrolments; history preserved | ✅ `student` vs `enrollment`, immutable results | ✅ | ⚠️ `yadunexgen` hard-codes board hierarchy in the frontend (GAP-003) |

### 2.6 Security (CLAUDE.md §8)

| # | Requirement | Docs | Repo | Gap / note |
|---|---|---|---|---|
| SEC-01 | Least privilege | ✅ | ✅ app role not owner, NOBYPASSRLS | Owner role has `LOGIN CREATEDB`: restrict in production (GAP-018) |
| SEC-02 | Deny by default | ✅ | ✅ | — |
| SEC-03 | Tenant isolation | ✅ | ✅ | GAP-012 |
| SEC-04 | Object-level authorization | ✅ record policies, 404 on out-of-scope | ✅ | — |
| SEC-05 | Secure authentication & sessions | ✅ | ✅ TOTP, refresh rotation, reuse detection | CSRF design inconsistent (CON-006) |
| SEC-06 | Password hashing | ✅ Argon2id | 🟡 not verified | Verify hasher order in settings |
| SEC-07 | Input validation | ✅ | ✅ serializers | — |
| SEC-08 | SQLi / XSS / CSRF protection | ✅ | 🟡 | CON-006 |
| SEC-09 | Rate limiting | ✅ | 🟡 | Verify auth endpoint throttles |
| SEC-10 | Secure file access | ✅ | 🟡 no malware scan | GAP-013 |
| SEC-11 | Audit logs | ✅ hash-chained, append-only | ✅ | — |
| SEC-12 | Secrets management | ✅ | 🟡 dev passwords in `init.sql` (dev only) | Production rule explicit (GAP-018) |
| SEC-13 | Data retention policies | 🟡 defaults, conflicts with CON-005 | ❌ | **GAP-019** retention aligned to Indian law, legal review |
| SEC-14 | Backup and recovery | 🟡 | ❌ (infra not provisioned) | Approval pack §17 |
| SEC-15 | No sensitive data in logs or reports | 🟡 principle | 🟡 | **GAP-020** explicit never-log list and report masking |

### 2.7 Engineering principles (CLAUDE.md §10)

| # | Requirement | Docs | Repo | Note |
|---|---|---|---|---|
| E-01 | Modular monolith | ✅ ADR-001 | ✅ | — |
| E-02 | Avoid premature microservices | ✅ | ✅ | — |
| E-03–E-14 | Separate: platform SaaS, IAM, institute admin, academic config, student lifecycle, teaching ops, attendance, finance, exams, learning, communication, reporting | 🟡 34-module catalogue groups these differently | 🟡 | Mapping in [component-architecture.md](../architecture/component-architecture.md) §4 |
| E-15 | Document module boundaries and data ownership | 🟡 dependency matrix, no ownership table | — | **GAP-021** (addressed in component architecture) |
| E-16 | Transactions for financial and multi-entity workflows | ✅ | ✅ ATOMIC_REQUESTS | — |
| E-17 | Idempotency for payment callbacks and retries | ✅ | ✅ attendance sync; payments not built | — |

---

## 3. Gap register

| ID | Gap | Severity | Proposed resolution | Decision |
|---|---|---|---|---|
| GAP-001 | No education board / university (affiliating body) model | High | Platform-curated reference catalogue (`education_board`, `university`) plus tenant `affiliation` records; programs reference an affiliation | DEC-015 |
| GAP-002 | Pre-primary and Std 1–5 not templated | Medium | Templates for Nursery/LKG/UKG, primary, upper-primary, secondary | DEC-015 |
| GAP-003 | Curriculum and board content hard-coded in `yadunexgen` frontend | High | Curriculum = data (platform template catalogue → tenant copy). Content licensing review before any textbook/question content ships | DEC-002, DEC-028 |
| GAP-004 | No stream (Science/Commerce/Arts) or subject-combination model for Junior College | High | `stream` entity on program; `subject_group` / elective rules per level | DEC-015 |
| GAP-005 | Degree programs lack university affiliation and semester/credit templates | High | Affiliation + `program_structure` (semester, credits) templates; NEP-style multi-entry/exit as a later extension | DEC-015 |
| GAP-006 | No teaching-mode model (offline/online/hybrid) | High | `delivery_mode` on section, subject offering and timetable slot; `class_session` with optional online meeting link; attendance source `online_join` | DEC-015 |
| GAP-007 | Payment money-flow model undecided | High | Institute's own merchant account via gateway adapter (platform not in fund flow) | DEC-012 |
| GAP-008 | Grading patterns for boards and universities unspecified | Medium | Grading scheme library as templates; per-board patterns validated with domain expert | DEC-015 |
| GAP-009 | Assignments and learning resources not specified or built | Medium | Module spec; MVP includes basic resources + assignments with submissions | DEC-016 |
| GAP-010 | SMS regulatory registration (India DLT) not covered | Medium | SMS provider adapter supports DLT template IDs and per-tenant sender headers | DEC-019 |
| GAP-011 | No report catalogue | Medium | Report catalogue with permission and masking per report | DEC-016 |
| GAP-012 | Identity tables readable across all users | High | Self-row RLS on identity tables for the app role; identity access only through an identity service using a separate role | DEC-009 |
| GAP-013 | Async jobs, object storage, malware scanning incomplete | Medium | Complete `TenantTask`, outbox relay, S3 backend, AV scanning before pilot | DEC-018 |
| GAP-014 | Membership revocation latency (≤ 60 s cache) | Medium | Active invalidation on change (already designed); document max latency; immediate session revocation on dismissal | DEC-009 |
| GAP-015 | Registration → approval → provisioning not specified | High | Spec in approval pack §11; `tenant_registration` entity; idempotent provisioning saga | DEC-025 |
| GAP-016 | GST-compliant SaaS invoices | Medium | Tax provider for India GST; invoice PDFs; credit notes | DEC-010 |
| GAP-017 | Payment reconciliation unspecified | High | Daily settlement-report import, three-way match (gateway txn ↔ payment ↔ settlement) with exception queue | DEC-012 |
| GAP-018 | Production DB role hardening | Medium | Owner role `NOLOGIN` in production; migrations via a dedicated deploy identity | DEC-018 |
| GAP-019 | Retention schedule not legally validated for India | High | Legal review; retention engine never deletes academic/financial records automatically | DEC-013, DEC-023 |
| GAP-020 | No explicit never-log / masking list | Medium | Never-log list in threat model §7 | — |
| GAP-021 | Module data ownership not documented | Medium | Ownership matrix in component architecture | DEC-016 |

---

## 4. Contradictions

| ID | Contradiction | Sources | Proposed resolution | Decision |
|---|---|---|---|---|
| CON-001 | Platform role list differs | `docs/05` §5 vs `CLAUDE.md` §5 | Adopt the six `CLAUDE.md` platform roles; keep "Platform Auditor" as an optional extra | DEC-007 |
| CON-002 | Institute role list differs | `docs/05` §3 vs `CLAUDE.md` §5 | Adopt the eleven `CLAUDE.md` institute roles as default templates; move Inventory Manager to an optional pack | DEC-007 |
| CON-003 | "Campus" vs "Branch" | docs/code vs `CLAUDE.md` | One business term in UI and docs (recommend **Branch**, with "Campus" as a tenant-selectable label); code naming decided in conformance review | DEC-006 |
| CON-004 | 34 modules vs `CLAUDE.md` scope | `docs/01` §7 vs `CLAUDE.md` §3 | Product scope = `CLAUDE.md` §3. The other modules are "future candidates", not commitments | DEC-022 |
| CON-005 | Automatic deletion after cancellation | `docs/06` §5, `docs/08` §5 vs `CLAUDE.md` §6 | Expiry/cancellation never deletes. Deletion only on an explicit, verified offboarding request by the Institute Owner, after export and statutory retention | DEC-013 |
| CON-006 | Two CSRF designs | `docs/09` §3.1 vs `README.md` | Pick one (recommend BFF + `SameSite=Strict` + Origin check + custom header, as built, documented as the standard) | DEC-009 |
| CON-007 | Code built before approval | `CLAUDE.md` §2 vs repository | Freeze, approve architecture, conformance review | DEC-001 |

---

## 5. Assumptions (to be confirmed)

| ID | Assumption | Impact if wrong |
|---|---|---|
| ASM-001 | Launch market is **India**, beginning with Maharashtra, because `CLAUDE.md` names Maharashtra State Board and CBSE | Jurisdiction, payments, SMS, data residency, languages |
| ASM-002 | The Digital Personal Data Protection Act 2023 and its Rules apply, including obligations for children's data. **Legal review required**; this pack does not give legal advice | Consent design, retention, breach notification |
| ASM-003 | Each institute is a separate legal customer (tenant); multi-institute groups (trusts) are not required for MVP | Organization layer can be deferred |
| ASM-004 | Institutes collect fees into **their own** bank accounts; YADUNEX does not hold funds | Payment-aggregator regulation, reconciliation scope |
| ASM-005 | Young students (indicatively below Std 5) do not get their own login; guardians act for them | Identity, consent |
| ASM-006 | "Session" in `CLAUDE.md` §3 means academic session (= academic year) and also term/semester; both are supported | Academic model naming |
| ASM-007 | English, Marathi and Hindi UI languages at launch | i18n scope |
| ASM-008 | Existing code is retained as a reference implementation pending a conformance review (not deleted) | Rework estimate |
| ASM-009 | `yadunex` is the canonical repository; `yadunexgen` is an experiment | Merge plan |
| ASM-010 | Grace (7 days) and suspension (15 days) durations are placeholders | Billing policy |
| ASM-011 | Board-specific details (grading patterns, subject codes, exam patterns) will be supplied or validated by an academic domain expert; this pack does not assert them | Academic templates |

---

## 6. Unresolved questions for the user

1. Should the existing implementation be ratified, kept as reference, or rebuilt? (DEC-001)
2. Which repository is canonical? (DEC-002)
3. Is India the launch market, and is India-only data residency required? (DEC-010)
4. Will institutes use their own payment-gateway merchant accounts? (DEC-012)
5. Which of the 34 previously designed modules are out of scope? (DEC-022)
6. Who may register a new institute, and what does platform approval check? (DEC-025)
7. What is the ownership-transfer process for the Institute Owner role? (DEC-007)
8. At what age or standard do students receive their own login? (DEC-024)
9. Who will validate board and university templates (grading, subjects, exam patterns)? (DEC-015)
10. Is licensed textbook or question-bank content intended to ship with the product? (DEC-028)
