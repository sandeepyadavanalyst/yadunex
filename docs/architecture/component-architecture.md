# YADUNEX — Container and Component Architecture (C4 Levels 2–3)

| Field | Value |
|---|---|
| Version | 1.0 (for user review) |
| Date | 2026-12-07 |
| Status | **Approved 2026-12-07** (approval pack §23 item 8). |
| Parent | [architecture-approval-pack.md](architecture-approval-pack.md) §5, §14 |
| Builds on | `docs/03-multi-tenant-architecture.md` §2, §6; `docs/04-module-dependency-matrix.md`; ADR-001 |

## 1. Architectural style (proposed)
**Modular monolith**: one backend codebase and one deployable image, run as several process types (API, workers, scheduler). Business capabilities are separated into **modules** with explicit public interfaces, owned data and declared dependencies. This follows `CLAUDE.md` §10 and the existing ADR-001.

Services are extracted later only when a measured need appears (independent scaling, a different availability target, or team autonomy). The module boundaries below are drawn so that extraction stays possible.

## 2. Containers (C4 Level 2)

```mermaid
flowchart TB
    subgraph Clients
        WEB["Institute web portal<br/>(SSR web app + BFF)"]
        CON["Platform console<br/>(separate web app + BFF,<br/>separate host)"]
        MOB["Mobile app<br/>(iOS / Android)"]
        PUB["Public pages<br/>(admission form, registration,<br/>verification, payment return)"]
    end

    EDGE["Edge: CDN + WAF + load balancer / ingress"]

    subgraph Backend["Backend: modular monolith (one image)"]
        API["API process<br/>/api/v1 (tenant), /platform/v1,<br/>/public/v1, /webhooks"]
        WRK["Worker processes<br/>(queues: default, notify, reports,<br/>imports, billing, webhooks)"]
        SCH["Scheduler (single leader)"]
        RLY["Outbox relay"]
    end

    subgraph Data
        PG[("PostgreSQL<br/>shared DB, shared schema,<br/>tenant_id + RLS")]
        RR[("Read replica<br/>reports")]
        RD[("Redis<br/>cache, rate limits, broker")]
        S3[("Object storage<br/>tenant-prefixed keys")]
        KMS[("Secrets manager + KMS")]
    end

    OBS["Observability<br/>(logs, metrics, traces, errors)"]

    WEB & PUB --> EDGE
    CON --> EDGE
    MOB --> EDGE
    EDGE --> API
    API --> PG & RD & S3 & KMS
    WRK --> PG & RR & RD & S3 & KMS
    SCH --> RD
    RLY --> PG
    RLY --> RD
    API & WRK --> OBS
```

| Container | Responsibility | Technology (recommended, see [technology-stack-recommendation.md](technology-stack-recommendation.md)) |
|---|---|---|
| Institute web portal | All tenant roles on web; BFF holds tokens in httpOnly cookies | Next.js (React, TypeScript) |
| Platform console | Platform roles only; separate deployment, host and session | Next.js |
| Mobile app | Faculty, student, guardian, director; offline attendance queue | React Native (Expo) |
| Public pages | Anonymous flows; strictly limited API surface | Part of the web portal |
| API process | REST APIs, authentication, tenant context, authorization | Django + DRF |
| Workers | Notifications, imports, reports, billing, webhook processing | Celery |
| Scheduler | Billing cycle, reminders, retention jobs, metrics | Celery beat (single leader) |
| Outbox relay | Publishes domain events from the DB outbox | Python process |
| PostgreSQL | System of record | PostgreSQL 16+ (managed) |
| Redis | Cache, rate limits, broker. **Not** a system of record | Redis 7 (managed) |
| Object storage | Files, exports, receipts, report cards | S3-compatible, SSE-KMS |

## 3. Backend components (C4 Level 3)

```mermaid
flowchart TB
    subgraph Edge["Request pipeline"]
        MW1["Request ID + logging"] --> MW2["Authentication<br/>(session / token)"]
        MW2 --> MW3["Tenant context resolver<br/>(membership-derived)"]
        MW3 --> MW4["Tenant state guard<br/>(active / read-only / blocked)"]
        MW4 --> MW5["Entitlement guard"]
        MW5 --> MW6["Permission guard<br/>(scoped RBAC)"]
    end

    subgraph Platform["Platform layer (always on)"]
        IAM["Identity & Access<br/>(users, sessions, MFA, memberships,<br/>roles, assignments, authorizer)"]
        TEN["Tenancy & Provisioning<br/>(registration, tenants, branches,<br/>lifecycle, data placement)"]
        SUB["Subscription & Billing<br/>(plans, subscriptions, entitlements,<br/>quotas, SaaS invoices)"]
        CFG["Configuration engine"]
        AUD["Audit & security events"]
        NUM["Numbering"]
        WF["Workflow / approvals"]
        FIL["Files"]
        NTF["Notification delivery"]
        EVT["Events / outbox"]
        PRV["Privacy & retention"]
    end

    subgraph Business["Business modules (toggleable per tenant)"]
        INS["Institute administration"]
        ACA["Academic configuration"]
        ADM["Admissions"]
        SLC["Student lifecycle"]
        PEO["Faculty & staff"]
        TOP["Teaching operations<br/>(timetable, class sessions)"]
        ATT["Attendance"]
        FIN["Finance (fees)"]
        EXM["Examinations & results"]
        LRN["Learning<br/>(resources, assignments)"]
        COM["Communication"]
        REP["Reporting & dashboards"]
    end

    MW6 --> Business
    Business --> Platform
    Platform --> DB[("PostgreSQL")]
```

### 3.1 Layering inside each module

| Layer | Contents | Rule |
|---|---|---|
| `manifest` | Code, version, dependencies, permissions, features, settings, events, navigation | Single source for catalogue sync and boundary linting |
| `api` | Serializers, viewsets, command endpoints | Thin; validation and calls into services only |
| `services` | Business rules, transactions, state machines | Only place that mutates the module's tables |
| `models` | Tenant-scoped persistence | Owned by this module only |
| `public` | DTOs and functions other modules may call | The only importable surface |
| `events` / `handlers` | Published and consumed domain events | Handlers idempotent; run with tenant context from the event envelope |
| `policies` | Record-level access rules | Compiled to query filters, never post-filtered |

## 4. Module catalogue mapped to CLAUDE.md §10

The table maps the capability areas `CLAUDE.md` asks to separate onto proposed modules. Existing code packages are listed for traceability only (they are not approved).

| CLAUDE.md area | Proposed module(s) | Existing code package | MVP? (see [mvp-scope.md](../project/mvp-scope.md)) |
|---|---|---|---|
| Platform SaaS functionality | `tenancy`, `subscription` (incl. billing, entitlements), platform console API | `platform_core/tenancy`, `platform_core/billing`, `platform_api` | Yes |
| Identity and access management | `identity`, `access` (roles, assignments, authorizer) | `platform_core/identity`, `platform_core/rbac` | Yes |
| Institute administration | `institute` (profile, branding, branches, departments, settings) | `tenancy`, `configuration`, `modules/department` | Yes |
| Academic configuration | `academics` (boards/universities reference, programs, streams, levels, subjects, curricula, years, terms, sections/batches, offerings) | `modules/academics` | Yes |
| Student lifecycle | `admissions`, `students` (students, guardians, enrolments, transfers, promotion, leaving) | `modules/admissions`, `modules/students` | Yes |
| (People) | `staff` (faculty and administrative staff profiles) | `modules/faculty`, `modules/hr` | Yes |
| Teaching operations | `teaching` (timetable, class sessions, delivery mode, substitutions) | `modules/timetable` | Yes (timetable v1 + delivery mode) |
| Attendance | `attendance` (student), `staff_attendance` | `modules/attendance`, `modules/hr` | Yes |
| Finance | `fees` (structures, invoices, payments, receipts, concessions, refunds, reconciliation) | — (not built) | Yes |
| Examinations | `exams` (schemes, schedules, marks), `results` (computation, publication, report cards) | — (not built) | Yes (basic) |
| Learning management | `learning` (resources, assignments, submissions) | `modules/lms`, `modules/documents` | Partial (resources + basic assignments) |
| Communication | `notify` (core delivery), `comms` (announcements, messaging) | `platform_core/notify`, `modules/comms` | Yes |
| Reporting | `reports` (catalogue, async exports), dashboards | dashboard in web app | Basic |

Modules previously designed but **outside `CLAUDE.md` scope** (library, hostel, transport, inventory, procurement, placement, alumni, helpdesk, events, certificates beyond TC/bonafide) are deferred, pending DEC-022.

## 5. Data ownership

Each table has exactly **one owning module**. Only the owner writes it. Other modules read it through the owner's `public` interface or a reporting read model.

| Owning module | Owns (principal entities) | Main consumers |
|---|---|---|
| `identity` | user, credential, MFA factor, auth session, login event, password reset | all (via authentication) |
| `tenancy` | tenant registration, tenant (institute), branch, domain, data placement, tenant lifecycle event, membership, person profile | all |
| `access` | role, role permission, role assignment, permission override, support access grant | all guards |
| `subscription` | plan, plan version, entitlement, add-on, subscription, override, usage counter, SaaS invoice, SaaS payment | entitlement guard, console |
| `institute` | institute settings, department/org unit, holiday calendar | academics, staff, attendance |
| `academics` | board/university reference, affiliation, program, stream, program level, subject, curriculum, academic year, term, section/batch, subject offering, teaching assignment | almost all business modules |
| `admissions` | admission cycle, enquiry, application, application document | students, fees |
| `students` | student, guardian, guardian link, enrolment, transfer, promotion record, leaving record | attendance, fees, exams, learning, comms |
| `staff` | faculty profile, staff profile, employment record, branch allocation | teaching, attendance, access (derived scopes) |
| `teaching` | period template, timetable version, timetable slot, class session, substitution | attendance |
| `attendance` | attendance session, attendance record, summary, condonation | exams (eligibility), reports |
| `staff_attendance` | staff check-in, day register, regularization | reports |
| `fees` | fee head, fee structure, installment plan, fee assignment, invoice, payment, allocation, receipt, concession, refund, gateway transaction, settlement | students (dues view), exams (eligibility) |
| `exams` | assessment scheme, exam, exam paper, mark entry | results |
| `results` | grading scheme, result batch, student result, report card | students (promotion), reports |
| `learning` | learning resource, assignment, submission | reports |
| `comms` | announcement, audience rule, message thread | notify |
| `notify` | notification, delivery, template, device token | — |
| `files` | stored file, scan status | all attachments |
| `audit` | audit log, security event | console, institute audit view |
| `reports` | report definition, report run, export file | — |
| `privacy` | consent record, data request, retention policy, legal hold | all (retention jobs) |

## 6. Dependency rules

1. Business modules depend on platform modules; platform modules never import business modules (they use registries, e.g. scope types registered by `academics`).
2. A module may import only another module's `public` interface, and only if declared in its manifest `depends_on`.
3. Cross-module writes go through public functions (synchronous, same transaction) or domain events (asynchronous, idempotent).
4. Cross-module reads for reports go through public query functions or reporting views on the read replica.
5. Rules 1–4 are enforced by an import-boundary linter in CI.

Hard dependencies (MVP modules only):

```mermaid
flowchart LR
    PLAT["Platform layer"]
    INS[institute] --> PLAT
    ACA[academics] --> INS
    STF[staff] --> INS
    ADM[admissions] --> ACA
    ADM --> STU
    STU[students] --> ACA
    TCH[teaching] --> ACA & STF
    ATT[attendance] --> ACA & STU
    ATT -. soft .-> TCH
    FEE[fees] --> STU & ACA
    EXM[exams] --> ACA & STU
    RES[results] --> EXM
    LRN[learning] --> ACA & STU
    COM[comms] --> PLAT
    REP[reports] -. soft .-> ACA & STU & ATT & FEE & EXM
```

## 7. Cross-cutting services (platform API used by modules)

| Service | Purpose |
|---|---|
| `AccessContext` | Who (user, membership), where (tenant, branch), what (scopes, roles) |
| `require_permission(code, target)` | Scoped RBAC check, deny by default |
| `require_feature(code)` / `consume_quota(code, n)` | Entitlements and limits |
| `config.get(key, branch=…)` | Resolved configuration with branch override and locking |
| `numbering.next(code, scope)` | Gap-free numbers where required (receipts, invoices) |
| `workflow.start(definition, subject)` | Configurable approvals |
| `files.attach(...)` | Tenant-scoped storage with scanning |
| `notify.send(template, audience)` | Multi-channel delivery with quotas |
| `audit.record(...)` | Append-only audit with masking |
| `events.publish(...)` | Transactional outbox |

## 8. Process types and scaling

| Process | Scales on | Notes |
|---|---|---|
| API | CPU / requests per second | Stateless |
| Workers | Queue depth per queue | Per-tenant concurrency caps for heavy jobs |
| Scheduler | Single leader | Jobs fan out per tenant as tenant tasks |
| Outbox relay | Outbox backlog | At-least-once delivery |
