# YADUNEX — Architecture Review Pack (Phase 1)

Status: **Draft for technical review**. Date: 2026-12-02.
No implementation code has been written yet, as the brief (§19) requires. This pack must be reviewed and the open decisions in §3 resolved before Phase 2 starts.

## 1. Deliverable index

| # | Deliverable (brief §19) | Document |
|---|---|---|
| 1 | Product Requirements Document | [01-PRD.md](01-PRD.md) |
| 2 | Software Requirements Specification | [02-SRS.md](02-SRS.md) |
| 3 | Multi-Tenant Architecture Document | [03-multi-tenant-architecture.md](03-multi-tenant-architecture.md) §1, §4–§6 |
| 4 | System Architecture Diagram | [03-multi-tenant-architecture.md](03-multi-tenant-architecture.md) §2 |
| 5 | Tenant Isolation Strategy | [03-multi-tenant-architecture.md](03-multi-tenant-architecture.md) §5 |
| 6 | Platform and Institute Hierarchy | [03-multi-tenant-architecture.md](03-multi-tenant-architecture.md) §3 |
| 7 | Module Dependency Matrix | [04-module-dependency-matrix.md](04-module-dependency-matrix.md) |
| 8 | Dynamic Role & Permission Matrix | [05-rbac-permission-matrix.md](05-rbac-permission-matrix.md) |
| 9 | Subscription & Entitlement Architecture | [06-subscription-entitlement-architecture.md](06-subscription-entitlement-architecture.md) |
| 10 | Database ER Diagram | [07-database-erd.md](07-database-erd.md) |
| 11 | Database Data Dictionary | [08-data-dictionary.md](08-data-dictionary.md) |
| 12 | API Architecture | [09-api-architecture.md](09-api-architecture.md) |
| 13 | UI/UX Design System | [10-ui-ux-design-system.md](10-ui-ux-design-system.md) |
| 14 | Desktop Dashboard Wireframes | [11-wireframes.md](11-wireframes.md) §A |
| 15 | Mobile Application Wireframes | [11-wireframes.md](11-wireframes.md) §B |
| 16 | Development Roadmap | [12-development-roadmap.md](12-development-roadmap.md) |
| 17 | Testing Strategy | [13-testing-strategy.md](13-testing-strategy.md) |
| 18 | Deployment Architecture | [14-deployment-architecture.md](14-deployment-architecture.md) |
| — | Architecture Decision Records | [adr/](adr/) (ADR-001 … ADR-010, plus the template and Module Spec template) |

## 2. Architectural gaps found in the brief, and the proposed resolutions

| # | Gap / contradiction | Proposed resolution | Where |
|---|---|---|---|
| G1 | The mobile stack says "React Native **with** Flutter". These are competing frameworks, and using both doubles cost. | **React Native (Expo, TypeScript)** only. It shares the API client, types, tokens and i18n with the Next.js web. | ADR-003 |
| G2 | Super Admin is listed as one of the 10 "default role templates", but the brief also requires platform administration to be separate from institute administration. | Super Admin is a **platform-realm role** with no tenant membership. The other 9 are tenant templates. Platform and tenant permission namespaces cannot mix (DB constraint). | 05 §3, §5 |
| G3 | "Super Admin has complete control" conflicts with "never access another institute's data without explicit authorization" and with privacy duties. | Platform staff see **aggregated, non-PII metrics** by default. Tenant data access needs a **time-boxed, reason-coded support access grant**, which is visible to the tenant and fully audited. | 03 §7, SRS FR-PLT-002 |
| G4 | "Organization owns multiple institutes" vs "institute = tenant". Who sees consolidated organization data? | The organization is a commercial grouping. Org-level people get memberships in each institute. Consolidated org reports come from an explicitly authorized aggregate pipeline, not cross-tenant queries. | 03 §4, FR-TEN-004 |
| G5 | "Never delete historical data" vs data-protection erasure rights and tenant offboarding. | A retention engine with legal holds. Academic and financial records are retained per jurisdiction pack. Erasure = anonymization where retention is not mandated. Offboarding = export, then crypto-shred of the tenant data key after the grace period. Module disablement never deletes. | 08 §5, NFR-PRV |
| G6 | "Enforce isolation at the database layer" for campus too? | RLS enforces **tenant** isolation (the customer boundary). Campus, department and record restrictions are enforced in the service and query layer, because campus is an authorization scope inside one customer, not a customer boundary. | ADR-002 |
| G7 | A role selector plus multi-role users: does choosing a role reduce rights? | By default it is a UI focus filter and the server uses the union of rights. An optional tenant setting, "strict role switching", limits server rights to the active assignment. | 05 §2 |
| G8 | Phase 9 (apps) comes after all backend phases, so UI would be validated very late. | Web and mobile are built **alongside** each backend phase. A feature is "done" only with its UI. | 12 §2 |
| G9 | Communication and Document Management are listed as toggleable modules, yet other modules rely on notifications and file attachments. | Split into **always-on core services** (`notify`, `files`) and **toggleable feature modules** (`comms` UI and announcements, the `documents` DMS UI). | 04 §2 notes |
| G10 | Payroll and general-ledger accounting are implied by "financial operations" and "staff" but not listed. | Out of scope for v1. Ledger exports and integrations instead; payroll is a later module or an integration. | PRD §6.2 |
| G11 | Gap-free numbering for receipts and invoices is a legal requirement in many jurisdictions; the brief only says "numbering sequences". | The numbering service supports `gap_free` sequences with row-locked counters and immutable documents. | 08 §3, ADR-009 |
| G12 | Mobile "offline-friendly" scope is undefined. Unbounded offline writes are risky. | Offline is limited to attendance marking, submission drafts and read caches. Writes are idempotent and server-authoritative, with conflict UI. | 09 §5.7 |

## 3. Open decisions that need business sign-off

| # | Decision | Options / recommendation | Blocks |
|---|---|---|---|
| D1 | **Launch market(s) and jurisdictions** | For example India first (DPDP Act 2023, GST, UPI gateways) vs global. This determines privacy pack, tax provider, payment gateways and default locale. | P2 (privacy defaults), P7 (fees) |
| D2 | **Payment gateway(s)** for tenant fee collection and SaaS billing | Depends on D1 (for example Razorpay/PayU/Cashfree for India, Stripe for global). The design supports multiple providers via an adapter. | P7 |
| D3 | **Cloud provider and primary region** | AWS / GCP / Azure. The design is cloud-agnostic via Kubernetes and Terraform. | P2 infrastructure |
| D4 | **Mobile framework confirmation** (G1) | Recommend React Native (Expo). | P5 |
| D5 | **Beachhead segment** | Recommend multi-campus K-12 + coaching first (PRD §3). | Template priority in P4 |
| D6 | **SMS / WhatsApp / email providers** | Depends on D1. | P6 |
| D7 | **Supported UI languages at launch** | For example English + Hindi (+ one regional language). RTL is ready but not launched. | P2 i18n setup |
| D8 | **Platform domain name** | Docs use `yadunex.app` as a placeholder. | P2 |
| D9 | **Plan pricing and limits** | The seed catalog in 06 §4 is a placeholder for commercial validation. | P3 |
| D10 | **Team size and target pilot date** | The roadmap assumes about 12 people. The pilot (R1) lands about 11 months after kickoff with one squad. A second squad shortens P5–P8. | Roadmap |

> **Status 2026-12-07:** this list is superseded by `docs/decisions/open-decisions.md`. D1 resolved by DEC-010 (India, Maharashtra first); D4 resolved by DEC-017 (React Native with Expo). Note: the statement above that no implementation code has been written is out of date (see `docs/audit/documentation-audit.md` AUD-001).

## 4. Summary of the foundation (one-paragraph view)
YADUNEX is a **Django/DRF modular monolith** with strict, linter-enforced module boundaries and module manifests. **PostgreSQL** uses a **shared schema, `tenant_id` on every tenant row, Row-Level Security bound to a transaction-local tenant GUC, and composite tenant foreign keys**, behind a **data-placement router** so that enterprise tenants can move to dedicated databases or regional cells without code changes. Identity is **global and credential-only**. Everything personal is **tenant-owned** and reached only through an **active membership**. Access is the AND of **subscription entitlements** (versioned plans, add-ons, overrides, quotas) and **dynamic scoped RBAC** (code-declared permissions, tenant-editable roles, scoped assignments, deny-wins overrides, record policies). A **versioned configuration engine** with institute → campus inheritance and locking removes institute-specific code. **Immutable audit, outbox events, gap-free numbering and immutable financial and academic documents** protect history. One **OpenAPI contract** feeds a generated TypeScript client shared by the **Next.js** web portal, the separate **platform console** and the **React Native** apps.

## 5. Proposed next step after approval
Start **Phase 2 — Platform Foundation**, with the first vertical slice:
1. Monorepo skeleton, CI (lint, types, tests, migration linter), docker-compose dev environment.
2. `tenancy` + `identity` + RLS framework + TenantContext + isolation test harness (built **before** any business module).
3. Auth (password + TOTP, sessions, institute switching), RBAC engine, config engine, audit.
4. Platform console v1: create and approve a tenant, campuses, invite Institute Admin.
5. Demo: two tenants, a shared user with different roles in each, and the isolation suite green.
