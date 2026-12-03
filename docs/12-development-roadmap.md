# YADUNEX — Development Roadmap (Deliverable #16)

## 1. Team assumption (for estimates)
Durations assume one core team: 1 tech lead/architect, 4 backend, 2 web, 2 mobile, 1 QA automation, 1 DevOps (0.5–1), 1 product designer, 1 product manager. Estimates are ranges. Each phase ends with a **gate review** (exit criteria below). Adding a second squad from Phase 5 roughly halves Phases 7–8.

## 2. Phase plan

```mermaid
gantt
    title YADUNEX delivery plan (indicative)
    dateFormat  YYYY-MM-DD
    axisFormat  %b %y
    section Foundation
    P1 Discovery & Architecture        :p1, 2026-12-07, 4w
    P2 Platform Foundation             :p2, after p1, 10w
    P3 SaaS Management                 :p3, after p2, 5w
    section Core ERP
    P4 Academic Foundation             :p4, after p3, 6w
    P5 People Management               :p5, after p4, 6w
    P6 Operational ERP                 :p6, after p5, 8w
    P7 Finance & Examinations          :p7, after p6, 10w
    section Extended
    P8 Extended ERP                    :p8, after p7, 14w
    section Clients
    P9 Web portal (continuous)         :p9a, after p2, 60w
    P9 Mobile apps (from P5)           :p9b, after p4, 50w
    section Release
    Pilot (R1) with 3-5 institutes     :milestone, m1, after p7, 0d
    P10 Hardening & Commercial GA      :p10, after p7, 8w
```

The web portal and the mobile apps are **built alongside each backend phase**, not as a separate phase at the end. The "Phase 9" bar shows that continuous work. Each backend feature is "done" only when its web UI (and its mobile UI if it is in mobile scope) ships with it.

| Phase | Scope | Key deliverables | Exit criteria (gate) |
|---|---|---|---|
| **P1 Discovery & Architecture** (this set of docs) | Brief §19 deliverables | Approved docs; resolved open decisions; clickable Figma prototype of the shell and three dashboards; repo skeleton; CI pipeline | Architecture sign-off; ADRs accepted; backlog for P2–P4 groomed |
| **P2 Platform Foundation** | Identity, auth (pwd, MFA-TOTP, sessions), tenancy, RLS framework, platform console v1, institute onboarding, campus, org units, RBAC engine, config engine, audit, numbering, files, notify-core, outbox, module framework | Running multi-tenant platform with two demo tenants | Isolation suite green on all endpoints; RLS linter in CI; RBAC acceptance tests; pen-test of auth (internal); p95 < 200 ms on core endpoints |
| **P3 SaaS Management** | Plans/versions, subscriptions & lifecycle, entitlements & quotas, module enable/disable with dependencies, SaaS invoicing, usage metering, platform dashboard v1 | Super Admin can sell, trial, upgrade, suspend, reactivate | Lifecycle state machine fully tested; entitlement enforcement on all module endpoints (meta-test); suspension → read-only verified |
| **P4 Academic Foundation** | Academic years, terms, programs, curriculum, subjects, sections, subject offerings, teaching assignments, calendars/holidays, rooms, timetable v1 | K-12, college and coaching templates configurable without code | Three reference institutes configured purely via UI/API |
| **P5 People Management** | Admissions (forms, workflow), students, guardians + links, faculty, staff, bulk import, ID cards, transfers, promotion v1; **mobile app shell + auth + institute switching** | Full student lifecycle up to enrollment | Admission → enrollment E2E; guardian multi-child works; mobile login/switch passes security tests |
| **P6 Operational ERP** | Student attendance (web + mobile + offline), staff attendance, leave, communication (announcements, push, SMS, email), document management, LMS v1 (content + progress) | Daily operations usable on mobile | Offline attendance sync tests; notification quotas enforced; attendance thresholds alerting |
| **P7 Finance & Examinations** | Fee heads/structures, installments, concessions, invoices, payment gateway adapter (first provider), offline receipts, refunds, reconciliation, expenses v1, exams, marks entry, moderation, results engine, report cards, certificates | **R1 pilot-ready** | Financial E2E with reconciliation; immutable documents verified; results computation cross-checked against hand-calculated fixtures for 3 grading schemes |
| **P8 Extended ERP** | Inventory & assets, library, transport, hostel, helpdesk, events, procurement, placement, alumni, assignments/quizzes v2, advanced BI | Professional & Enterprise plan content | Each module passes the module DoD (below) |
| **P10 Hardening & Commercial GA** | Load tests at target scale, external pen-test, DR drill, UAT with pilots, docs (admin guide, user guides, API docs), store submissions, SLOs and on-call | **GA** | All acceptance criteria in brief §20 demonstrated; zero critical/high open security findings |

### 2.1 Pilot (R1) MVP scope
Platform foundation + SaaS + academics + admissions + students/guardians + faculty + attendance + fees (one gateway) + basic exams/results + communication + documents + basic reports. Clients: web for all roles; mobile for student, guardian and faculty.

## 2.2 Status (updated 2026-12-02)

| Phase | Status | Notes |
|---|---|---|
| P1 Discovery & Architecture | Done | This document set |
| P2 Platform Foundation | Done (slice 1) | Tenancy + RLS, identity/MFA, RBAC, config, audit, module framework, platform API, web portal and console shells. Open items: self-registration approval, support-access grants, Celery/outbox delivery, OpenAPI annotations for APIViews. |
| P3 SaaS Management | Done | Versioned plans, subscriptions and lifecycle, entitlements (modules, limits, metered, API rate), invoicing and manual payments, billing cycle, revenue metrics, console and portal UI. Open items: payment gateway (D2), tax provider per jurisdiction (D1), scheduler wiring (Celery beat), PDF invoices. |
| P4 Academic Foundation | Done | Departments, years/terms, programs/levels, subjects, curricula, sections, offerings, teaching assignments, rooms, calendar; timetable v1 with DB-enforced clash detection; scoped RBAC down to subject offerings with derived teacher scopes; K-12/college/coaching templates (exit criterion verified by test). Open items: assisted timetable generation, substitutions, per-student electives (needs P5 enrollment), year rollover and promotion (P5). |
| P5 People Management | Done | Admissions (cycles, custom form fields, public application form, review → offer → enroll), students, guardians shared across siblings, enrollments with capacity and roll numbers, transfers with separation of duties, promotion (detain/graduate), withdrawal, all-or-nothing CSV import, faculty and staff profiles, numbering service; `self`/`linked` relational RBAC scopes for student and guardian self-service. Mobile shell (Expo): login, MFA, institute switching, tokens in Keychain/Keystore, single-flight refresh rotation, force-update floor. Exit criteria verified by E2E (admission → enrollment, guardian with two children, native token flow) and backend security tests. Open items: ID cards and documents (need the `files` service), photo upload, per-student electives, mobile E2E on devices (Maestro).
| UX foundation (cross-cutting) | Done | Design tokens with light/dark themes, responsive role-based shell (collapsible sidebar, mobile drawer, breadcrumbs, Ctrl+K search), notification centre (notify core service), profile & security (password reset/change, 2-step setup, devices), role-aware dashboard with charts, advanced data tables (server paging/sort, export), confirmations, toasts, skeletons, error boundaries, draft autosave, PWA, and axe WCAG AA checks in CI. See docs/10 §9 for what is still open (files, reports, real-time push). |
| P6 Operational ERP | In review | Student attendance (daily or period-wise registers; one offline-safe sync endpoint for web and mobile: idempotent client op ids, per-student conflict detection, edit window with audited corrections; section and student summaries; low-attendance alerts to guardians and class teachers, once a month, never blocked by quotas), leave (types, live balances, working days skipping weekly offs and holidays, approvals with separation of duties, supporting documents), faculty/staff attendance (check-in/out, day register), announcements (scoped audiences, quota-checked email/SMS/push, inbox, read receipts, delivery report), documents library, LMS v1 (content per subject, progress), core files service (content-checked uploads, storage quota, owner-decided access, safe downloads) and notify delivery (providers, all-or-nothing quota). Mobile: offline attendance queue (persisted, ordered, single-flight, replay-safe) and announcements. Exit criteria verified: offline sync (unit tests + E2E against the real API), notification quotas (backend tests: over-quota sends nothing), attendance threshold alerting (backend + E2E). Open items: real SMS/WhatsApp/push providers (D6), push token registration in the app (needs the provider), S3 storage backend, malware scanning, QR self check-in, student leave/absence notes from guardians, Maestro device E2E. |

## 3. Definition of Done (every module)
1. Manifest complete (deps, permissions, features, settings, events, nav).
2. Models tenant-scoped, RLS + composite FKs, data dictionary updated.
3. Services carry the business logic. API layer is thin. OpenAPI documented.
4. Permissions + entitlements on every endpoint; record policies implemented.
5. Audit on all mutations; sensitive reads/exports audited.
6. Unit + service + API + isolation + permission tests; coverage ≥ 85% on services.
7. Web UI (and mobile UI where in scope) using design-system components; a11y checks pass.
8. Seeds/defaults for each institute template; migration plan for existing tenants.
9. Reports registered in the report catalog; dashboard widgets registered.
10. Docs: module spec, admin guide section, ADRs if needed.

## 4. Repository structure (monorepo, ADR-010)
```
yadunex/
  backend/              Django project (modular monolith), pyproject, tests
  apps/web/             Next.js tenant portal
  apps/admin/           Next.js platform console (separate deploy)
  apps/mobile/          React Native (Expo) app
  packages/api-client/  Generated TS client from OpenAPI
  packages/design-tokens/  Style Dictionary tokens → Tailwind + RN
  packages/ui/          Web component library (+ Storybook)
  packages/i18n/        Message catalogs
  infra/                Docker, Helm charts, Terraform
  docs/                 These documents + ADRs
```

## 5. Engineering cadence
Two-week sprints; a demo per sprint on a staging environment with seeded multi-tenant data; trunk-based development with feature flags; ADR for every cross-module decision; weekly architecture review during P2–P3.
