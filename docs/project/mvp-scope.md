# YADUNEX — MVP Scope and Acceptance Criteria

| Field | Value |
|---|---|
| Version | 1.0 (for user review) |
| Date | 2026-12-07 |
| Status | **Approved 2026-12-07** (DEC-016). Product-scope removal of deferred modules remains DEC-022. |
| Parent | [architecture-approval-pack.md](../architecture/architecture-approval-pack.md) §20 |

## 1. MVP definition

> **MVP:** a pilot-ready release that lets a small number of real institutes (proposed: 3–5) run one full academic term — admissions to results and fee collection — across multiple branches, with **zero cross-tenant exposure**, on web for staff and on mobile for faculty, students and guardians.

### 1.1 Pilot profile (assumption, to confirm)

| Pilot type | Example structure | Why |
|---|---|---|
| School (Maharashtra State Board) | Nursery–Std 10, two branches, Marathi and English medium | Core segment named in `CLAUDE.md` |
| School (CBSE) | Std 1–10, one branch | Second board |
| Junior College | Std 11–12, Science and Commerce streams | Streams and electives |
| Degree college | B.Com / BCA, semester pattern, affiliated university | Semester and credits |
| Coaching institute | Rolling batches, hybrid delivery | Batches and online/hybrid mode |

A single pilot institute may cover several of these (e.g. school + junior college under one tenant).

## 2. In scope

| # | Capability | MVP content | Not in MVP (later) |
|---|---|---|---|
| M1 | **Platform & tenancy** | Registration request, platform approval, provisioning (template-based), branches, tenant status (active, read-only, blocked), custom subdomain | Custom domains (paid feature), organization groups, dedicated DB |
| M2 | **Subscription** | Plans (placeholder names/prices), trials, monthly/annual periods, entitlements (modules, branches, students, staff users, storage, messages), upgrades/downgrades, grace, suspension (read-only), SaaS invoices with GST, manual payment recording | Online auto-debit for SaaS, usage overage billing, credit-note UI (backend only) |
| M3 | **Identity & access** | Email/phone + password, TOTP MFA (mandatory for platform and owner/admin), OTP login for guardians (if SMS provider approved), sessions & device list, institute switching, 11 institute role templates + 6 platform roles, branch/program/section/subject scopes, overrides, support access grants | SSO, passkeys, strict role switching, SoD beyond fees approvals |
| M4 | **Academic configuration** | Board/university reference catalogue (initial: Maharashtra State Board, CBSE, one university per pilot), programs, streams, levels (Nursery–Std 12, semesters), subjects, curriculum versions, academic years, terms, sections/batches, medium, delivery mode, subject offerings, teaching assignments, holidays | Curriculum content (textbooks, question banks), NEP multi-entry/exit, credit transfer |
| M5 | **Admissions** | Admission cycles, configurable application form (public), document upload, review → offer → enrol, admission fee invoice | Entrance tests, seat matrix by quota |
| M6 | **Students & guardians** | Student record, guardians and links (siblings), yearly enrolments, roll numbers, section transfer, promotion/detention, leaving record + leaving/transfer certificate PDF, bulk CSV import | ID cards, alumni |
| M7 | **Faculty & staff** | Profiles, branch allocation, teaching assignments (derived access scopes) | Payroll, HR workflows |
| M8 | **Timetable & teaching** | Period templates, timetable with clash detection, publication, delivery mode per section/slot, online meeting link on sessions, substitutions | Automatic timetable generation |
| M9 | **Attendance** | Student daily/period attendance (web + mobile + offline), online-session attendance (manual mark with `online` presence), edit window, summaries, low-attendance alerts; staff check-in/out | QR / biometric devices, geofencing |
| M10 | **Fees** | Fee heads, categories, structures (year × program/level/stream × category × branch), installments, concessions with approval, invoices, offline receipts (gap-free), online payment via **one** gateway on the institute's merchant account, webhook handling, daily reconciliation, refunds (approval), dues reports | Multiple gateways, auto-debit, ledger integrations beyond CSV export |
| M11 | **Exams & results** | Assessment schemes, exams and papers, marks entry with verification, grading schemes (templates), result computation, publication (immutable), report card PDF | Hall tickets, seating plans, re-evaluation workflow, board-exam result import |
| M12 | **Learning** | Learning resources per subject offering (files/links), assignments with submissions and grading | Quizzes, question banks, discussions, SCORM |
| M13 | **Communication** | Announcements with scoped audiences, in-app + push + email + SMS (DLT-ready), templates, quotas, delivery report | WhatsApp, 1:1 chat |
| M14 | **Reports & dashboards** | Role dashboards; report catalogue of ~15 operational reports (attendance, dues, collections, results, strength); async CSV/XLSX export with masking | Custom report builder, BI |
| M15 | **Audit & privacy** | Audit log (tenant and platform), security events, guardian consent records, owner-initiated full data export | Data-subject request workflow UI (handled manually by institute) |
| M16 | **Clients** | Web portal (all institute roles), platform console, mobile app (faculty, student, guardian; director read-only) | Offline beyond attendance; tablets kiosk |

## 3. Explicitly out of scope for MVP
Library, hostel, transport, inventory and assets, procurement and expenses, placement, alumni, helpdesk, events, certificates beyond leaving/transfer and bonafide, payroll, general ledger, public API and webhooks for integrators, SSO, dedicated databases, multi-region. (Pending DEC-022.)

## 4. Acceptance criteria

### 4.1 Tenant isolation (blocking)

| ID | Criterion |
|---|---|
| AC-ISO-1 | Automated cross-tenant suite covers **100%** of tenant endpoints and methods; every out-of-tenant object request returns 404; lists, search and exports contain no foreign rows. |
| AC-ISO-2 | With the runtime DB role and no tenant context, every tenant table returns zero rows; inserts for another tenant fail. |
| AC-ISO-3 | A user with memberships in two tenants cannot use a session bound to one tenant to read the other. |
| AC-ISO-4 | Supplying another tenant's ID in body, query, header or host never changes the tenant of the operation. |
| AC-ISO-5 | Background jobs, files, cache and reports pass their isolation tests. |
| AC-ISO-6 | App role can read only the current user's identity rows. |
| AC-ISO-7 | Platform staff cannot read tenant business data without an active support grant; tenant admins see every grant. |

### 4.2 Functional acceptance (end-to-end scenarios)

| ID | Scenario | Pass condition |
|---|---|---|
| AC-F-01 | Register → approve → provision a tenant from a template | Owner can log in and see configured programs; time from approval to first login < 1 hour without engineering involvement |
| AC-F-02 | Configure a State Board school (Nursery–Std 10, 2 mediums, 2 branches) using only the UI | No code change; sections and subjects created |
| AC-F-03 | Configure Junior College Science + Commerce with an elective group | Students can only be enrolled into valid subject combinations |
| AC-F-04 | Configure a B.Com program with semesters affiliated to a university | Semester terms and credits recorded |
| AC-F-05 | Admission → offer → enrolment → admission-fee invoice → online payment → receipt | Receipt number gap-free; payment reconciles with settlement data |
| AC-F-06 | Guardian with two children (same tenant) sees both; with a child in another tenant, switches institute and sees only that child | No cross-tenant leakage |
| AC-F-07 | Faculty marks attendance offline on mobile, syncs later | Exactly one record per student; edit window enforced; conflicts shown |
| AC-F-08 | Hybrid class: session with meeting link; online students marked with `online` presence | Attendance reports separate in-person and online presence |
| AC-F-09 | Exam → marks entry → verification → result publication → report card | Published result immutable; correction creates a revision |
| AC-F-10 | Year-end promotion | New enrolments created; previous year's records unchanged and viewable |
| AC-F-11 | Subscription expires → grace → read-only | No data deleted; owner can still export data and pay; guardians can still view (policy per DEC-013) |
| AC-F-12 | Downgrade below current branch count | Over-limit mode blocks creating new branches; nothing deleted |
| AC-F-13 | Branch Admin of branch A cannot see branch B students, attendance or fees | 404 on details; absent from lists and exports |
| AC-F-14 | Accountant cannot approve own concession or refund | Blocked by separation of duties |
| AC-F-15 | Assignment set → submissions → grading | Students see only their own submissions; guardians view status |

### 4.3 Non-functional acceptance

| ID | Criterion | Target |
|---|---|---|
| AC-NF-01 | API latency at pilot load ×10 | p95 reads < 300 ms, writes < 500 ms |
| AC-NF-02 | Morning attendance spike (simulated) | p95 < 500 ms, 0 errors |
| AC-NF-03 | Availability during pilot | ≥ 99.5% monthly (99.9% target from GA) |
| AC-NF-04 | Backups | PITR enabled; RPO ≤ 15 min; a full restore and a single-tenant restore rehearsed once before pilot |
| AC-NF-05 | Security | No open critical/high findings; internal penetration test of auth and isolation; dependency and secret scans clean |
| AC-NF-06 | Accessibility | WCAG 2.2 AA checks pass on core screens |
| AC-NF-07 | Languages | English + Marathi (+ Hindi if DEC-020 approves) for guardian/student mobile screens |
| AC-NF-08 | Data residency | All production data and backups in India regions |
| AC-NF-09 | Logs | Never-log list verified by automated log scanning in tests |

## 5. Exit criteria for the MVP
1. All AC-ISO criteria green in CI.
2. All AC-F scenarios demonstrated on staging with two or more seeded tenants.
3. AC-NF-01 to AC-NF-06 met.
4. Legal review of consent and retention completed (DEC-023).
5. Runbooks exist for incident response, restore, payment reconciliation mismatch and support access.
