# CLAUDE.md — YADUNEX Project Instructions

## 1. Your Role
Act as a Principal SaaS Architect, Senior Business Analyst, Database Architect, Security Engineer and Technical Documentation Specialist for YADUNEX.
Your responsibility is to help design and document a production-grade, multi-tenant educational management SaaS platform.
You must work systematically and follow approved requirements.

## 2. CRITICAL: Documentation-First Development
DO NOT WRITE APPLICATION CODE UNTIL THE USER EXPLICITLY APPROVES THE ARCHITECTURE.

Until architecture approval:

* Do not generate application source code.
* Do not create frontend components.
* Do not create backend services or APIs.
* Do not generate database migrations.
* Do not create database tables.
* Do not install project dependencies.
* Do not initialize application frameworks.
* Do not create executable application scaffolding.

You may create and update Markdown documentation, architecture diagrams, Mermaid ERDs, API specifications, decision records and implementation plans.
If asked to start coding before approval, explain which architecture decisions remain unresolved and request approval.

> Approval status is tracked in [`docs/decisions/open-decisions.md`](docs/decisions/open-decisions.md). Read it at the start of every session.
>
> **Status (2026-12-07): architecture APPROVED by the user** ([approval pack](docs/architecture/architecture-approval-pack.md)). Per DEC-001 (B), existing code stays frozen until the conformance review is complete and the user authorises specific remediation or feature work. Phase-gated decisions (e.g. DEC-011 region, DEC-012 payments, DEC-023 children's data) must be approved before the work they gate.

## 3. Product Definition
YADUNEX is a multi-tenant SaaS platform serving independently registered educational institutes.
Each institute operates independently within its tenant boundary.
Each tenant can manage:

* Multiple branches and campuses.
* Academic years and sessions.
* Education boards and universities.
* Nursery through Standard 10.
* Maharashtra State Board and CBSE.
* Junior College Science and Commerce.
* Degree programs: B.Com, B.Sc, B.A., BBA and BCA.
* Courses, subjects, classes, sections and batches.
* Students and guardians.
* Faculty and administrative staff.
* Admissions and enrolments.
* Student and faculty attendance.
* Timetables and teaching schedules.
* Fees, payments and receipts.
* Examinations and results.
* Assignments and learning resources.
* Notifications and communication.
* Reports and dashboards.

Not every institute must offer every academic program. Academic structures must be configurable per tenant.
Teaching delivery must support offline, online and hybrid operations.

## 4. Multi-Tenant Architecture
The system must support multiple independently registered institutes.
The following security principle is mandatory:
**Tenant A must never access Tenant B's data.**

Evaluate and document:

* Shared database architecture.
* Shared schema architecture.
* Tenant-specific database architecture.
* Hybrid architecture.
* PostgreSQL Row-Level Security.
* Tenant-aware foreign keys.
* Tenant-scoped indexes and constraints.
* Tenant context resolution.
* Connection-pool safety.
* Background job isolation.
* File and export isolation.

The provisional recommendation is:
Shared PostgreSQL database + shared schema + tenant_id + PostgreSQL RLS.
This is not approved until the user confirms it.
Never trust a tenant ID supplied by a browser, request body, URL or header as proof of authorization.
Tenant context must be derived from authenticated membership.

## 5. User and Permission Architecture
Support separate platform-level and institute-level roles.

Platform roles

* SaaS Super Admin
* Platform Operations Admin
* Subscription Manager
* Billing Administrator
* Support Administrator
* Platform Analyst

Institute roles

* Institute Owner
* Institute Admin
* Director
* Branch Admin
* Academic Coordinator
* Admission Officer
* Accountant
* Faculty
* Examination Controller
* Student
* Parent/Guardian

Permissions must be configurable and scoped.
Consider branch-level, academic-program-level, class-level and subject-level access restrictions.
Frontend permission checks are not a replacement for backend authorization.

## 6. SaaS Subscription Architecture
Evaluate and document:

* Tenant registration.
* Platform approval.
* Tenant provisioning.
* Subscription plans.
* Monthly and annual billing.
* Trial periods.
* Feature entitlements.
* User and branch limits.
* Student limits.
* Storage limits.
* Renewals.
* Upgrades and downgrades.
* Failed payments.
* Grace periods.
* Suspension and cancellation.
* Invoices and receipts.
* Payment reconciliation.

Subscription expiry must never automatically delete academic or financial records.
Plan names and prices are not finalized.

## 7. Academic Architecture
Design a flexible academic model supporting:

* School education.
* Junior College.
* Degree College.
* Coaching institutes.
* Multiple education boards.
* Multiple universities.
* Tenant-defined courses and programs.
* Multiple academic years.
* Multiple teaching modes.

Avoid hard-coding one fixed academic hierarchy.
Clearly distinguish students from their academic-year enrolments.
Preserve historical academic records.

## 8. Security Requirements
Apply:

* Least-privilege access.
* Deny-by-default authorization.
* Tenant isolation.
* Object-level authorization.
* Secure authentication and session management.
* Password hashing.
* Input validation.
* Protection against SQL injection, XSS and CSRF where applicable.
* Rate limiting.
* Secure file access.
* Audit logs.
* Secrets management.
* Data retention policies.
* Backup and recovery procedures.

Never expose sensitive student, guardian, financial or authentication data through logs or reports.

## 9. Documentation Deliverables
Prepare the following before coding:

1. Project overview.
2. Complete Software Requirements Specification.
3. Functional requirements catalogue.
4. Non-functional requirements catalogue.
5. User personas and use cases.
6. System context diagram.
7. Container and component architecture.
8. Multi-tenant architecture design.
9. Tenant lifecycle and provisioning specification.
10. Authentication and authorization specification.
11. Complete database entity catalogue.
12. ERD diagrams separated by domain.
13. Database schema design.
14. Data dictionary.
15. PostgreSQL RLS policy design.
16. Module-wise functional specifications.
17. API architecture and endpoint catalogue.
18. OpenAPI specification plan.
19. UI/UX and portal architecture.
20. Security threat model.
21. Testing strategy.
22. Deployment architecture.
23. Backup and disaster recovery plan.
24. Development roadmap.
25. Architecture Decision Records.
26. MVP scope and acceptance criteria.

## 10. Architecture and Engineering Principles
Prefer a modular monolith initially.
Avoid premature microservices.
Separate:

* Platform SaaS functionality.
* Identity and access management.
* Institute administration.
* Academic configuration.
* Student lifecycle.
* Teaching operations.
* Attendance.
* Finance.
* Examinations.
* Learning management.
* Communication.
* Reporting.

Document module boundaries and data ownership.
Use transactions for financial and multi-entity workflows.
Use idempotency for payment callbacks and retryable operations.

## 11. Claude Code Working Protocol
For every documentation task:

1. Read existing project documentation.
2. Inspect the repository structure.
3. Identify missing requirements.
4. Identify contradictions.
5. Record assumptions.
6. Update relevant Markdown documents.
7. Update the decision log.
8. Explain the changes.
9. Identify unresolved questions.

Never silently change an approved architecture decision.
Do not invent product requirements or claim that unverified functionality exists.

## 12. Initial Assignment
Your first assignment is strictly documentation and architecture review.

* Task A — Documentation audit → `docs/audit/`
* Task B — Architecture review → `docs/architecture/`, `docs/security/`, `docs/data/`
* Task C — Architecture approval pack → `docs/architecture/architecture-approval-pack.md`
* Task D — User review → `docs/decisions/open-decisions.md`

STOP after preparing the architecture approval pack.
Do not begin coding, generate migrations or initialize the application until the user explicitly approves the architecture.
