# YADUNEX — Architecture Approval Pack

| Field | Value |
|---|---|
| Version | 1.1 |
| Date | 2026-12-07 |
| Status | **ARCHITECTURE APPROVED (2026-12-07)** by the user: all 19 *Gate: Architecture* decisions and checklist items 8–11 (§23). Open items that do not block the architecture: DEC-011 (cloud provider/region), DEC-012, DEC-014, DEC-019–021, DEC-023, DEC-024, DEC-028. Per DEC-001 (B), the conformance review of existing code precedes any code change. |
| Governing instructions | [`/CLAUDE.md`](../../CLAUDE.md) |
| Decisions to approve | [open-decisions.md](../decisions/open-decisions.md) (28 decisions) |

**Supporting documents**

| Topic | Document |
|---|---|
| Documentation audit | [../audit/documentation-audit.md](../audit/documentation-audit.md) |
| Requirements gap analysis | [../audit/requirements-gap-analysis.md](../audit/requirements-gap-analysis.md) |
| System context | [system-context.md](system-context.md) |
| Containers and components, module boundaries, data ownership | [component-architecture.md](component-architecture.md) |
| Tenant request lifecycle | [tenant-request-lifecycle.md](tenant-request-lifecycle.md) |
| Technology stack | [technology-stack-recommendation.md](technology-stack-recommendation.md) |
| Threat model | [../security/tenant-threat-model.md](../security/tenant-threat-model.md) |
| ERD plan and entity catalogue | [../data/erd-design-plan.md](../data/erd-design-plan.md) |
| MVP scope and acceptance criteria | [../project/mvp-scope.md](../project/mvp-scope.md) |
| Earlier architecture pack (reused where consistent) | `docs/00`–`docs/14`, `docs/adr/` |

---

## 1. Executive summary

**What YADUNEX is.** A multi-tenant SaaS platform where each independently registered institute (a tenant) runs its own branches, academic programs (pre-primary to degree, school boards and universities, junior college streams, coaching batches), students and guardians, staff, admissions, attendance, timetables, fees, exams and results, learning resources and communication, without ever seeing another institute's data.

**What we found.**
- The repository already holds an earlier architecture pack (strong on generic multi-tenancy) **and Phase 2–6 application code built before any approval**. This breaks the documentation-first rule in `CLAUDE.md` and is the most important governance issue.
- The earlier design is largely sound for **tenant isolation** (shared schema + RLS + composite keys + isolation tests) and **entitlements vs permissions**.
- It is missing the **India-specific academic model** `CLAUDE.md` asks for (boards, universities, streams, medium, teaching modes), uses a **different role catalogue**, auto-deletes data after cancellation (**contradicts `CLAUDE.md`**), and leaves the **global identity tables** and **platform support access** unprotected or unbuilt.

**What we recommend.**
1. **Freeze** code changes; approve the architecture in this pack; then run a **conformance review** of the existing code before any reuse (DEC-001).
2. **Shared PostgreSQL database + shared schema + `tenant_id` + RLS**, defended in depth, with a data-placement abstraction for a later dedicated-DB tier (DEC-003, DEC-004).
3. **Global identity + per-tenant membership + per-tenant profile**; tenant context derived only from an active membership (DEC-005).
4. **Scoped RBAC** using the `CLAUDE.md` role catalogue, separate from **subscription entitlements** (DEC-007, DEC-008).
5. A **configurable academic model** with a platform-curated board/university reference catalogue and **enrolment per academic year** (DEC-015).
6. **Never auto-delete** on subscription expiry; read-only instead (DEC-013).
7. **Modular monolith** on Django/DRF + PostgreSQL + Redis/Celery, Next.js web and console, React Native (Expo) mobile, hosted in India (DEC-018, DEC-011).
8. An **MVP** that runs one full academic term for 3–5 pilot institutes (DEC-016).

**What happens next.** You approve, amend or reject the 28 decisions. No code, migrations or dependency installs happen until the decisions marked *Gate: Architecture* are approved.

---

## 2. Current state and approach

### 2.1 Current state (as found on 2026-12-07)

| Item | State |
|---|---|
| Requirements | `CLAUDE.md` (this session). Original "brief" cited by old docs is not in the repo. |
| Architecture docs | 15 docs + 10 ADRs (all "Proposed"), dated 2026-12-02 |
| Code | Django backend (tenancy, identity, RBAC, config, audit, billing, files, notify, numbering, search; academics, admissions, students, faculty, HR, department, timetable, attendance, comms, documents, LMS), Next.js web and admin, Expo mobile, CI. **Not built:** fees, exams, results, assignments, support access, self-registration, payment gateway. |
| Verification | Code was inspected statically only. Nothing was executed. Claims in READMEs about tests passing are **unverified**. |
| Second repo | `yadunexgen`: same docs, extra board curriculum content in the web app |

### 2.2 Approach taken
1. Treat `CLAUDE.md` as the requirements baseline.
2. Reuse the earlier documents wherever they are consistent with `CLAUDE.md`, and record every conflict.
3. Add what is missing (academic reference model, registration/provisioning, roles, threat model, retention rule).
4. Present every choice as a recommendation with alternatives, awaiting approval.

---

## 3. Product architecture

### 3.1 Capability map

```mermaid
flowchart TB
    subgraph PLATFORM["Platform (YADUNEX operator)"]
        P1["Tenant registration,<br/>approval, provisioning"]
        P2["Plans, subscriptions,<br/>entitlements, SaaS billing"]
        P3["Platform console,<br/>support access, metrics"]
    end
    subgraph IAM["Identity & access"]
        I1["Login, MFA, sessions"]
        I2["Memberships, roles,<br/>scoped permissions"]
    end
    subgraph TENANT["Per institute (tenant)"]
        T1["Institute administration<br/>(profile, branches, departments, settings)"]
        T2["Academic configuration<br/>(affiliations, programs, streams, levels,<br/>subjects, years, sections, delivery modes)"]
        T3["Student lifecycle<br/>(admissions, students, guardians,<br/>enrolments, promotion, leaving)"]
        T4["Staff<br/>(faculty, administrative staff)"]
        T5["Teaching operations<br/>(timetable, class sessions, online/hybrid)"]
        T6["Attendance<br/>(students, staff)"]
        T7["Finance<br/>(fees, payments, receipts, reconciliation)"]
        T8["Examinations & results"]
        T9["Learning<br/>(resources, assignments)"]
        T10["Communication"]
        T11["Reports & dashboards"]
    end
    PLATFORM --> IAM --> TENANT
```

### 3.2 Portals

| Portal | Users | Notes |
|---|---|---|
| Platform console (`admin.<domain>`) | Six platform roles | Separate app, host and session; MFA mandatory |
| Institute web portal (`{slug}.<domain>` or central login) | All institute roles | Branded per tenant; navigation from effective permissions |
| Mobile app | Faculty, students, guardians, directors | Institute switching for multi-tenant users; offline attendance |
| Public pages | Applicants, prospective institutes, verifiers | Strictly limited, rate-limited |

---

## 4. System context
See [system-context.md](system-context.md): actors, external systems (payment gateways, SMS with DLT, email, push, video-meeting links, object storage/KMS) and eight trust boundaries (TB-1 to TB-8).

## 5. Application component architecture
See [component-architecture.md](component-architecture.md): containers (web, console, mobile, API, workers, scheduler, outbox relay, PostgreSQL, Redis, object storage), the request pipeline, platform layer vs business modules, the module catalogue mapped to `CLAUDE.md` §10, and the **data ownership matrix**.

---

## 6. Multi-tenancy evaluation

### 6.1 Options

| Option | Description |
|---|---|
| **A. Shared DB, shared schema, `tenant_id` + RLS** | All tenants in the same tables; every row carries `tenant_id`; PostgreSQL RLS enforces it |
| B. Shared DB, schema per tenant | One PostgreSQL schema per tenant; `search_path` switched per request |
| C. Database per tenant | One database (or instance) per tenant |
| D. Hybrid | A as default, C for selected enterprise tenants or regions ("cells") |
| E. Shared schema, application filtering only (no RLS) | `tenant_id` filters in code only |

### 6.2 Comparison

| Criterion | A. Shared + RLS | B. Schema/tenant | C. DB/tenant | D. Hybrid | E. App-only |
|---|---|---|---|---|---|
| Isolation strength | High (two independent layers + FKs) | High | Highest | High / Highest | **Low** (one missed filter = breach) |
| Cost per added tenant | Near zero | Low | **High** (instance or DB each) | Low default | Near zero |
| Ops at 1,000+ tenants | One schema to migrate | Migrations × N; catalogue bloat beyond ~1–2k schemas | N databases to patch, back up, monitor | Few dedicated DBs | Simple |
| Migrations | Once | N times; partial failures | N times | Once + few | Once |
| Connection pooling | Simple (transaction-local GUC) | `search_path` per transaction | Pool per DB | Router | Simple |
| Cross-tenant platform metrics | Aggregation jobs per tenant | Harder | Harder | Mixed | Easy (dangerously) |
| Noisy neighbour | Needs rate limits, partitioning | Same DB resources | Isolated | Isolated for dedicated | Needs controls |
| Per-tenant restore | Logical export by `tenant_id` | Schema dump | Native | Mixed | Logical |
| Data residency / contractual isolation | Region-level only | Region-level | Per tenant | Per tenant for dedicated | Region-level |
| Fit for 1,000 small/medium institutes | **Best** | Workable to a point | Poor (cost) | Good | Unacceptable |

### 6.3 Recommendation (DEC-003, DEC-004)
**Option A now, designed to grow into D.**
- Every tenant table: `tenant_id NOT NULL`, `UNIQUE (tenant_id, id)`, RLS `ENABLE` + `FORCE`, policy on a transaction-local setting.
- Composite tenant foreign keys make cross-tenant references impossible.
- Application-layer scoping raises without context (defence in depth).
- All data access goes through a router keyed by tenant, and keys are UUIDv7, so a tenant can later be moved to a dedicated database without code changes (hybrid tier built only when a customer requires it).
- Option E is rejected outright: it violates "Tenant A must never access Tenant B's data" as soon as one query is wrong.

**Cost and scalability implications.** A minimises infrastructure cost per tenant; cost tracks data volume. Main scale risks are write-heavy tables (attendance, audit, notifications), handled with monthly partitioning, tenant-leading indexes, summaries and read replicas (`docs/07` §8). The dedicated tier is a priced add-on.

---

## 7. Tenant isolation and RLS policy design

### 7.1 Defence-in-depth layers

| Layer | Control | Fails safe by |
|---|---|---|
| L1 Edge | Host selects branding only | Not trusted |
| L2 Authentication | Session bound to a membership; re-validated per request | 401/403 |
| L3 Tenant context | Set server-side from the active membership | Exception if missing |
| L4 ORM scoping | Default managers filter by tenant; refuse cross-tenant writes | Exception |
| L5 RLS | `ENABLE` + `FORCE`; non-owner `NOBYPASSRLS` app role | Zero rows / rejected write |
| L6 Composite FKs | `(tenant_id, x_id)` references | Constraint error |
| L7 Cache | `t:{tenant_id}:` key prefix | Key mismatch |
| L8 Jobs | Tenant header required; context re-established | Task fails |
| L9 Files | Tenant-prefixed keys; signed URLs after authorization | No access |
| L10 Search | Tenant filter in wrapper; FTS under RLS | No rows |
| L11 Exports | Tenant task, tenant prefix, audited download | No access |
| L12 Observability | Tenant IDs in logs; PII scrubbed | — |
| L13 Tests | Cross-tenant suite on every endpoint; DB RLS tests; meta-test | CI gate |
| **L14 Identity (new)** | Self-row RLS on identity tables | Zero rows |
| **L15 Platform access (new)** | Support access grants only | No membership |

### 7.2 Database roles

| Role | Login | Owns tables | BYPASSRLS | Used by |
|---|---|---|---|---|
| `yadunex_owner` | **No** (production) | Yes | n/a | Migrations via a deploy identity that assumes it |
| `yadunex_app` | Yes | No | **No** | API and workers |
| `yadunex_platform` | Yes | No | **No** (recommended change from `docs/03`) | Platform console API: platform tables + aggregated metrics; tenant data only via tenant context under a support grant |
| `yadunex_relay` | Yes | No | No | Outbox relay (outbox table only) |
| `yadunex_readonly_reports` | Yes | No | No | Read-replica report jobs, with tenant GUC |

No role used by application code has `BYPASSRLS`.

### 7.3 Policy templates

```sql
-- Tenant tables (generated by a migration operation; shown for review only)
ALTER TABLE <t> ENABLE ROW LEVEL SECURITY;
ALTER TABLE <t> FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON <t>
  USING      (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

-- Membership: tenant rows OR the current user's own rows (to list one's institutes at login)
CREATE POLICY membership_access ON membership
  USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
         OR user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

-- Identity tables (new, GAP-012): only the current user's own rows
CREATE POLICY self_only ON identity_user
  USING (id = NULLIF(current_setting('app.user_id', true), '')::uuid);
-- Login lookup goes through a SECURITY DEFINER function that returns only
-- (user_id, password_hash, status, mfa_required) for one hashed identifier.
```

### 7.4 Connection-pool safety
- Every request and every job runs in a database transaction; the tenant and user settings are set with `set_config(…, true)` (transaction-local), so they vanish at commit/rollback and cannot leak to the next user of a pooled connection.
- PgBouncer in **transaction** mode is therefore safe. Session-level `SET` is banned by lint.
- Test: open a new transaction on a reused connection and assert both settings are empty.

### 7.5 Tenant-scoped indexes and constraints
- `tenant_id` leads every composite index used by tenant queries, so the RLS predicate is index-assisted.
- Business uniqueness is always per tenant (`UNIQUE (tenant_id, admission_no)`), never global.
- Partitioned tables keep `tenant_id` in the primary key and indexes.

---

## 8. Tenant request lifecycle
See [tenant-request-lifecycle.md](tenant-request-lifecycle.md): eight invariants, resolution sources, web/mobile/console flows, guard order and error codes, jobs, files, exports, payment webhooks, and failure modes.

---

## 9. Identity and membership model (DEC-005)

### 9.1 Model

```mermaid
flowchart LR
    U["identity_user<br/>(global: login, password hash, MFA)<br/>NO personal data"] --> M1["membership<br/>Tenant A, active"]
    U --> M2["membership<br/>Tenant B, active"]
    M1 --> P1["person_profile in A<br/>(name, DOB, address as A knows it)"]
    M2 --> P2["person_profile in B"]
    M1 --> R1["role assignments in A<br/>(e.g. Faculty @ Section 9-A)"]
    M2 --> R2["role assignments in B<br/>(e.g. Parent/Guardian, linked)"]
    PS["platform_staff<br/>(platform realm only)"] -.- U
```

### 9.2 Rules
1. One person → at most one global identity (verified email and/or phone).
2. Access to a tenant exists **only** through a membership with status `active`.
3. All personal data lives in the tenant's `person_profile`; tenants never see each other's profiles or learn of other memberships.
4. Students (especially young children) may have a profile and enrolments **without** a login (DEC-024).
5. Guardians are tenant-owned records linked to students with per-link permissions (pay fees, view results, receive notifications).
6. Platform staff are identities with a `platform_staff` record and **no** tenant membership.
7. Ending a membership revokes its sessions immediately.

### 9.3 Membership lifecycle

```mermaid
stateDiagram-v2
    [*] --> invited: admin invites (email/phone)
    invited --> active: person accepts (creates or links identity)
    invited --> expired: invitation expires
    active --> suspended: admin suspends
    suspended --> active: admin restores
    active --> ended: leaves institute
    suspended --> ended: leaves institute
    ended --> [*]
```

### 9.4 Persona → role mapping

| `CLAUDE.md` role | Realm | Default scope | Notes |
|---|---|---|---|
| SaaS Super Admin | Platform | Platform | All platform functions; no tenant data by default |
| Platform Operations Admin | Platform | Platform | Tenant status, maintenance, health |
| Subscription Manager | Platform | Platform | Plans, trials, overrides |
| Billing Administrator | Platform | Platform | SaaS invoices, payments, reconciliation |
| Support Administrator | Platform | Platform | Support tickets; requests support access grants |
| Platform Analyst | Platform | Platform | Aggregated, non-PII metrics |
| Institute Owner | Tenant | Tenant | Contract, billing, ownership, export; cannot be removed by Admin |
| Institute Admin | Tenant | Tenant | Full administration except ownership functions |
| Director | Tenant | Tenant or branch | Oversight, approvals, analytics |
| Branch Admin | Tenant | Branch | Branch operations |
| Academic Coordinator | Tenant | Branch / program / department | Academic setup, timetable, attendance oversight |
| Admission Officer | Tenant | Branch / program | Admissions |
| Accountant | Tenant | Tenant or branch | Fees, receipts, reconciliation |
| Faculty | Tenant | Section / subject offering (derived) | Attendance, marks, resources, assignments |
| Examination Controller | Tenant | Tenant or branch | Exams, marks verification, results |
| Student | Tenant | Self | Own records |
| Parent/Guardian | Tenant | Linked students | Linked students' records, payments |

---

## 10. Authentication and authorization

### 10.1 Authentication (proposed standard)

| Aspect | Design |
|---|---|
| Credentials | Email or phone + password (Argon2id); breached-password check |
| MFA | TOTP; mandatory for platform roles and for Owner/Admin roles; enforceable by tenant per role |
| Guardians | OTP-based login allowed (SMS/email) if DEC-019 provider supports it |
| Sessions | Short-lived access token (≤ 10 min) + rotating refresh token with reuse detection |
| Web | BFF holds tokens; httpOnly `Secure` `SameSite=Strict` cookies; Origin check + custom header on unsafe methods |
| Mobile | Bearer tokens in secure storage (device-only, not backed up) |
| Lockout | Per account and per IP progressive delays |
| Device/session list | Users can revoke sessions; admins can force logout |
| Later | Passkeys, tenant SSO (SAML/OIDC) |

### 10.2 Authorization flow

```mermaid
flowchart TD
    A["Request with valid session"] --> B{"Active membership<br/>in session tenant?"}
    B -- no --> X1["403 / 404 + security event"]
    B -- yes --> C{"Tenant state"}
    C -- blocked --> X2["403 TENANT_UNAVAILABLE"]
    C -- read-only & write --> X3["403 TENANT_READ_ONLY"]
    C -- ok --> D{"Module entitled<br/>and enabled for branch?"}
    D -- no --> X4["403 MODULE_NOT_ENTITLED / DISABLED"]
    D -- yes --> E{"Permission granted at a scope<br/>covering the target?<br/>(user deny > user allow > role deny > role allow > deny)"}
    E -- no --> X5["403 (collection) / 404 (object)"]
    E -- yes --> F["Record policy compiled into query filter<br/>(branch, program, section, offering, self, linked)"]
    F --> G{"Separation of duties<br/>(approve own request?)"}
    G -- violates --> X6["403"]
    G -- ok --> H["Execute in transaction with RLS<br/>+ audit"]
```

### 10.3 Scope hierarchy (DEC-008)

```
tenant
 └─ branch
     └─ department (org unit, optional)
         └─ program (and stream)
             └─ section / batch (per academic year)
                 └─ subject offering
relationship scopes: self (student), linked (guardian → students)
```

A grant at a node covers the node and all descendants. Faculty scopes are **derived** from teaching assignments and class-teacher designations and update automatically.

### 10.4 Entitlements vs permissions
`allowed = entitlement(tenant, module/feature/limit) AND permission(member, code, scope) AND record policy`. Entitlements never reference users; permissions never reference plans (ADR-006).

---

## 11. Tenant lifecycle and subscription architecture

### 11.1 Registration, approval and provisioning (DEC-025)

```mermaid
sequenceDiagram
    autonumber
    participant R as Prospective institute
    participant PUB as Public registration
    participant PC as Platform console
    participant PROV as Provisioning service
    participant DB as PostgreSQL

    R->>PUB: Submit institute details, owner contact, institute type, requested plan
    PUB->>R: Verify email and phone (OTP)
    PUB->>DB: tenant_registration (status = verified)
    PC->>DB: Super Admin / Ops reviews (legitimacy, duplicates)
    alt rejected
        PC->>R: Rejection with reason
    else approved
        PC->>PROV: Provision(registration_id) [idempotent]
        PROV->>DB: Create tenant (status provisioning), subscription (trial)
        PROV->>DB: Clone role templates, apply academic template (affiliations, programs)
        PROV->>DB: Create head branch, enable entitled modules, seed config
        PROV->>DB: Invite owner (membership invited, Owner role)
        PROV->>DB: Tenant status → trialing
        PROV->>R: Owner invitation
    end
```

Provisioning is an idempotent saga: each step records completion so a retry resumes rather than duplicates.

### 11.2 Tenant lifecycle

```mermaid
stateDiagram-v2
    [*] --> provisioning: registration approved
    provisioning --> trialing: provisioning complete
    trialing --> active: subscription paid
    trialing --> read_only: trial ended unpaid
    active --> read_only: grace period ended unpaid
    read_only --> active: payment received
    active --> blocked: platform action (abuse, legal)
    read_only --> blocked: platform action
    blocked --> active: platform restores
    read_only --> closed: owner cancels or long non-payment
    closed --> active: reactivated by payment
    closed --> offboarding: OWNER requests deletion after export
    offboarding --> deleted_partial: statutory-expired data removed, certificate issued
    deleted_partial --> [*]
```

`closed` keeps all data and allows the Institute Owner to log in for export and billing. **No transition deletes data automatically** (DEC-013). `deleted_partial` means data whose legal retention has ended is removed; academic records that must be kept remain in restricted, read-only archival.

### 11.3 Subscription state machine (revised from `docs/06` §5)

```mermaid
stateDiagram-v2
    [*] --> trialing
    trialing --> active: paid
    trialing --> expired: trial ended
    active --> active: renewed / upgraded (immediate, prorated)
    active --> pending_downgrade: downgrade requested
    pending_downgrade --> active: period end, new plan version
    active --> past_due: invoice unpaid at due date
    past_due --> active: paid
    past_due --> grace: after N days
    grace --> active: paid
    grace --> suspended: grace ended
    suspended --> active: paid
    active --> cancelled: cancel at period end
    suspended --> cancelled: owner cancels
    expired --> active: purchase
    cancelled --> active: re-subscribe
```

There is **no `archived → delete` transition** (removed versus `docs/06`). Subscription status drives tenant status: `trialing/active/past_due/grace` → tenant usable; `suspended/expired` → read-only; `cancelled` past period end → closed.

### 11.4 Entitlements, limits and billing

| Element | Design |
|---|---|
| Plans | Versioned and immutable once published; existing subscribers stay on their version |
| Dimensions (DEC-014) | Modules, branches, students (active enrolments), staff users, storage, messages per month, custom domain, support level |
| Resolution | Override > plan version + add-ons > default, materialised per tenant and cached |
| Hard limits | Checked inside the creating transaction under a per-tenant lock (no overshoot) → `409 ENTITLEMENT_LIMIT_REACHED` |
| Downgrade below usage | Over-limit mode: no new records of that type; nothing deleted |
| Module loss | Module becomes read-only; data kept |
| Billing periods | Monthly and annual |
| Trials | Duration and trial limits per plan version |
| Failed payments | past_due → grace → suspended (read-only), with reminders |
| SaaS invoices | Gap-free numbering per financial year; GST lines (India); PDF; immutable; credit notes for corrections |
| SaaS payments | Platform merchant account via the same gateway adapter; manual recording with proof and verification |
| Reconciliation | Daily: gateway settlement report ↔ gateway transactions ↔ payments; mismatches to an exception queue for the Billing Administrator |
| Idempotency | Webhooks deduplicated by provider event ID; order creation by idempotency key |

---

## 12. Academic configuration architecture (DEC-015)

### 12.1 Principles
1. **No hard-coded hierarchy.** Boards, universities, programs, streams, levels, subjects and grading are **data**.
2. **Reference catalogue vs tenant configuration.** The platform curates a reference catalogue (boards, universities, curriculum templates). Tenants **copy** what they need and own their copy.
3. **Student ≠ enrolment.** A student is permanent; each academic year creates a new enrolment that points to a section. Year-specific facts (attendance, fees, marks, submissions) attach to the enrolment.
4. **History is preserved.** Closing a year never rewrites past enrolments, results or invoices.
5. **Delivery mode is explicit.** Offline, online or hybrid on the section, overridable per subject offering and per class session.

### 12.2 Model overview

```mermaid
flowchart TB
    subgraph REF["Platform reference catalogue (no tenant data)"]
        BRD["Education boards<br/>(e.g. Maharashtra State Board, CBSE)"]
        UNI["Universities / affiliating bodies"]
        TPL["Curriculum templates<br/>(levels, subjects, grading)<br/>validated by domain expert"]
    end
    subgraph TEN["Tenant configuration (RLS)"]
        AFF["Affiliations<br/>(tenant or branch → board/university)"]
        PRG["Programs<br/>category: pre-primary | school |<br/>junior college | degree | coaching"]
        STR["Streams<br/>(Science, Commerce, Arts)"]
        LVL["Program levels<br/>(Nursery…Std 10, Std 11–12,<br/>Semester 1…n, Module)"]
        SUB["Subjects + curriculum versions<br/>+ elective groups"]
        AY["Academic years → terms/semesters"]
        SEC["Sections / batches<br/>(branch, year, level, stream,<br/>medium, delivery mode)"]
        OFF["Subject offerings<br/>(section × subject × term)"]
    end
    subgraph PEOPLE["Student lifecycle"]
        STU["Student (permanent)"]
        ENR["Enrolment (per academic year)"]
    end
    BRD & UNI --> AFF
    TPL -. copied into .-> PRG & LVL & SUB
    AFF --> PRG --> STR & LVL
    PRG --> SUB
    LVL --> SEC
    AY --> SEC
    SEC --> OFF
    STU --> ENR --> SEC
```

### 12.3 How the required programs fit (illustrative; details to be validated, ASM-011)

| `CLAUDE.md` scope | Program category | Affiliation | Structure | Levels (example) | Streams |
|---|---|---|---|---|---|
| Nursery | pre-primary | Usually none (or board-recognised) | Annual | Nursery, LKG, UKG | — |
| Std 1–10, Maharashtra State Board | school | Board | Annual (terms) | Std 1 … Std 10 | — |
| Std 1–10, CBSE | school | Board | Annual (terms) | Std 1 … Std 10 | — |
| Junior College Science / Commerce | junior_college | Board (higher secondary) | Annual | Std 11, Std 12 | Science, Commerce |
| B.Com, B.Sc, B.A., BBA, BCA | degree | University | Semester, credits | Semester 1 … n | Optional specialisations |
| Coaching courses | coaching | None | Modular / rolling | Course modules | Optional (e.g. exam target) |

A single tenant may hold several of these, across branches, with different boards per branch.

### 12.4 Teaching delivery modes

| Mode | Meaning | Data |
|---|---|---|
| Offline | In-person class in a room | Room on timetable slot |
| Online | Remote class | Meeting URL on class session; attendance presence `online` |
| Hybrid | Some students in person, some online | Both; presence recorded per student |

MVP stores meeting links only (no video-platform integration).

---

## 13. Database architecture
See [erd-design-plan.md](../data/erd-design-plan.md): conventions, 14 data domains, complete entity catalogue (existing, changed and new entities), ERDs for platform/subscription, identity/access, academic reference and configuration, student lifecycle, teaching and attendance, finance, exams and results, learning and communication, plus the RLS policy plan per table class.

Key changes versus `docs/07`: academic reference model; streams, mediums, delivery modes; class sessions; enrolment-based attendance/fees/marks; registration, billing account, support access grant; gateway events, merchant accounts, settlements and reconciliation; report runs and tenant export.

---

## 14. Module boundaries and data ownership
See [component-architecture.md](component-architecture.md) §4–§6. Every table has one owning module; other modules use its public interface or events; CI enforces import boundaries.

---

## 15. API architecture

### 15.1 Surfaces

| Base path | Audience | Auth |
|---|---|---|
| `/api/v1/auth/*` | Everyone | Public → session |
| `/api/v1/me/*` | Signed-in user | Session (context, memberships, sessions, devices) |
| `/api/v1/{module}/*` | Tenant members | Tenant-bound session |
| `/public/v1/*` | Anonymous | Rate-limited; registration, admission form, verification, payment return |
| `/platform/v1/*` | Platform staff | Platform session (separate host, MFA) |
| `/webhooks/{provider}` | Gateways, messaging providers | Signature verification |

### 15.2 Conventions (reused from `docs/09`)
- Resource-oriented REST; state changes as command endpoints (`POST /fees/invoices/{id}:cancel`).
- **No tenant ID in any tenant API path, query or body.**
- RFC 9457 problem details with stable error codes; out-of-scope IDs → 404.
- Cursor pagination for large collections; allow-listed filters and sorts.
- `Idempotency-Key` for retryable writes (payments, attendance sync, imports).
- Optimistic concurrency with `If-Match` / version.
- Money as decimal strings with currency; dates in branch-local calendar; timestamps UTC.
- Async jobs for imports, exports and reports (`202` + run resource).

### 15.3 Endpoint catalogue outline (MVP)

| Module | Representative endpoints | Permission prefix |
|---|---|---|
| Auth | `POST /auth/login`, `/auth/mfa/verify`, `/auth/select-institute`, `/auth/refresh`, `/auth/logout` | — |
| Me | `GET /me/context`, `GET/DELETE /me/sessions`, `POST /me/devices` | — |
| Public | `POST /public/v1/registrations`, `GET/POST /public/v1/{slug}/admission-forms/{id}`, `GET /public/v1/verify/{code}` | — |
| Platform | `GET /platform/v1/registrations`, `POST …/{id}:approve`, `GET /platform/v1/tenants`, `POST …/{id}:suspend`, plans, subscriptions, invoices, support grants, metrics | `platform.*` |
| Institute | branches, departments, settings, modules | `institute.*` |
| Access | roles, role permissions, assignments, overrides, members, invitations | `access.*` |
| Academics | affiliations, programs, streams, levels, subjects, curricula, years, terms, sections, offerings, teaching assignments | `academics.*` |
| Admissions | cycles, forms, applications (`:offer`, `:enrol`, `:reject`) | `admissions.*` |
| Students | students, guardians, links, enrolments, transfers (`:approve`), promotions (`:publish`), leaving records | `students.*` |
| Staff | faculty, staff, allocations | `staff.*` |
| Teaching | period templates, timetables (`:publish`), class sessions, substitutions | `teaching.*` |
| Attendance | sessions, `sessions:sync` (offline), summaries, condonations | `attendance.*` |
| Fees | heads, categories, structures (`:approve`), invoices (`:generate`), payments, `payments:checkout`, receipts, refunds (`:approve`), reconciliation | `fees.*` |
| Exams/Results | schemes, exams, papers, marks (`:bulk-upsert`, `:verify`), result batches (`:compute`, `:publish`), report cards | `exams.*`, `results.*` |
| Learning | resources, assignments, submissions (`:grade`) | `learning.*` |
| Comms | announcements, templates, delivery reports | `comms.*` |
| Reports | catalogue, runs, downloads | `reports.*` |
| Files | `files:presign`, `files/{id}:complete`, `files/{id}/download` | per owning record |

The full catalogue is produced per module in its module specification after approval.

### 15.4 OpenAPI specification plan
1. OpenAPI 3.1 generated from code (drf-spectacular) and committed.
2. Every endpoint declares module, permission(s), scope resolver, audit level and idempotency.
3. CI: breaking-change detection (oasdiff), schema fuzzing (schemathesis), generated TypeScript client compiles for web and mobile.
4. Separate specs per surface: tenant, platform, public, webhooks.
5. Versioning: additive changes within `v1`; breaking changes require `v2` with at least 12 months' overlap for mobile clients.
6. Before implementation of each module, its endpoint list (from the module spec) is reviewed as a design artefact.

---

## 16. Security architecture
Detailed threats and controls: [tenant-threat-model.md](../security/tenant-threat-model.md).

| Area | Design |
|---|---|
| Least privilege | Non-owner DB roles; scoped RBAC; platform realm separated; support grants |
| Deny by default | Unknown permission → deny; module not entitled → deny |
| Object-level authorization | Record policies compiled into queries; 404 for out-of-scope |
| Input validation | Schema-validated serializers; allow-listed filters; ORM only, raw SQL reviewed |
| XSS / CSRF / SQLi | React escaping + CSP; one CSRF design; parameterised queries + RLS backstop |
| Rate limiting | Per IP, per user, per tenant; stricter on auth and public endpoints |
| Files | Type and size checks, malware scanning, tenant-prefixed private storage, short-lived signed URLs |
| Encryption | TLS 1.2+; encryption at rest; field-level encryption for government IDs, health notes, bank details with per-tenant data keys |
| Secrets | Secrets manager + KMS; nothing in repo or images; rotation runbooks |
| Audit | Append-only, hash-chained, masked; platform and tenant views; support actions flagged |
| Logging | Never-log list; PII scrubbing in error tracking |
| Retention | Per record class; never automatic deletion of academic/financial records on expiry |
| Children's data | Guardian consent records; no third-party trackers; legal review (DEC-023) |
| Supply chain | Lockfiles, scanning, SBOM, signed images |
| Testing | Isolation suite, permission matrix tests, DAST, external penetration test before GA |

---

## 17. Deployment topology, backup and DR

### 17.1 Topology (proposed; region per DEC-011)

```mermaid
flowchart TB
    U["Users"] --> DNS["DNS: *.domain, admin.domain, api.domain"]
    DNS --> CDN["CDN + WAF"]
    CDN --> LB["Load balancer / ingress (TLS)"]
    subgraph IN1["India primary region (multi-AZ)"]
        LB --> WEB["Web portal"]
        LB --> CON["Platform console<br/>(restricted ingress)"]
        LB --> API["API (autoscaled)"]
        API --> PGB["PgBouncer (transaction mode)"]
        WRK["Workers (autoscaled by queue)"] --> PGB
        SCH["Scheduler"]
        PGB --> PG[("PostgreSQL primary<br/>Multi-AZ")]
        PG --> RR[("Read replica")]
        API & WRK --> RED[("Redis")]
        API & WRK --> OBJ[("Object storage<br/>SSE-KMS")]
        API & WRK --> SM[("Secrets manager / KMS")]
    end
    subgraph IN2["India DR region"]
        BK[("Encrypted backups,<br/>WAL archive copies")]
        OBJR[("Replicated object storage")]
    end
    PG -. WAL + snapshots .-> BK
    OBJ -. replication .-> OBJR
```

Pilot may run on a simpler managed container platform with the same images; Kubernetes from early growth (see technology recommendation §8).

### 17.2 Environments
local → preview (per PR) → dev → staging (production-like synthetic data) → production → DR. Production data never flows to lower environments.

### 17.3 Backup and disaster recovery

| Item | Target / mechanism |
|---|---|
| RPO | ≤ 15 minutes (continuous WAL archiving, PITR) |
| RTO | ≤ 30 minutes for instance failure; ≤ 4 hours for regional disaster |
| Retention | PITR 35 days; monthly snapshots 1 year; yearly snapshots per financial retention (to confirm with legal) |
| Location | Backups encrypted and copied to the India DR region |
| Single-tenant restore | Restore snapshot to a scratch instance → export rows for one `tenant_id` → controlled merge/replace (runbook; rehearsed before pilot, then quarterly) |
| Object storage | Versioning + cross-region replication |
| Drills | Quarterly restore test; yearly region failover exercise |
| Redis | Not a system of record; outbox in PostgreSQL guarantees event recovery |

---

## 18. Technology stack recommendations
See [technology-stack-recommendation.md](technology-stack-recommendation.md). Summary: Python 3.12+ / Django 5 / DRF / Celery; PostgreSQL 16+ with RLS; Redis 7; S3-compatible storage; Next.js (web and separate console); React Native with Expo (mobile); OpenAPI-generated TypeScript client; Terraform; OpenTelemetry. Hosted in India.

---

## 19. Risk register

Likelihood (L) and impact (I): H = high, M = medium, L = low.

| ID | Risk | L | I | Mitigation | Owner | Decision |
|---|---|---|---|---|---|---|
| R-01 | Unapproved, unreviewed code is carried into production | H | H | Freeze; conformance review; remediation backlog | Product owner | DEC-001 |
| R-02 | Cross-tenant data exposure | L | **Critical** | 15-layer isolation; CI isolation suite; external pen test | Architect | DEC-003, DEC-009 |
| R-03 | Global identity enumeration via app role | M | H | Self-row RLS on identity; narrow login function | Architect | DEC-009 |
| R-04 | Platform staff access tenant data without control | M | H | Support access grants, tenant visibility, audit | Architect | DEC-009 |
| R-05 | Automatic deletion of records on expiry (current docs) | M | **Critical** | DEC-013 rule; retention engine tests | Product owner | DEC-013 |
| R-06 | Academic model too rigid for boards/universities/streams | M | H | Reference catalogue + templates as data; expert validation | Product owner | DEC-015 |
| R-07 | Scope creep (34-module legacy scope) | H | H | `CLAUDE.md` scope; MVP boundaries; deferred backlog | Product owner | DEC-016, DEC-022 |
| R-08 | Children's-data non-compliance (DPDP) | M | H | Legal review; consent records; no trackers; India residency | Product owner | DEC-023 |
| R-09 | Payment fraud or reconciliation errors | M | H | Signature + server-side status check; idempotency; daily reconciliation | Architect | DEC-012 |
| R-10 | Payment-aggregator regulatory exposure | M | H | Institute-owned merchant accounts | Product owner | DEC-012 |
| R-11 | SMS delivery blocked (DLT non-compliance) | M | M | DLT-capable provider; template registry | Product owner | DEC-019 |
| R-12 | Noisy neighbour degrades other tenants | M | M | Rate limits, job caps, partitioning, quotas | Architect | — |
| R-13 | Attendance/audit write volume at scale | M | M | Partitioning, summaries, replicas | Architect | — |
| R-14 | Curriculum content licensing (`yadunexgen`) | M | M | Structure only until rights cleared | Product owner | DEC-028 |
| R-15 | Two diverged repositories cause rework | H | M | One canonical repo | Product owner | DEC-002 |
| R-16 | Mobile offline sync conflicts | M | M | Limited offline scope; idempotent sync; server authority | Architect | DEC-027 |
| R-17 | Team capacity unknown; roadmap unrealistic | M | H | Re-baseline roadmap after approval | Product owner | — |
| R-18 | Vendor lock-in (cloud) | L | M | Containers, Terraform, standard PostgreSQL | Architect | DEC-011 |
| R-19 | Over-configurability hurts usability | M | M | Opinionated templates per segment; progressive disclosure | Product owner | DEC-015 |
| R-20 | Single-tenant restore not rehearsed | M | H | Runbook + rehearsal before pilot | Architect | — |

---

## 20. MVP boundaries
See [mvp-scope.md](../project/mvp-scope.md). In short: platform + subscription (manual SaaS payments) + identity/access + academic configuration (boards, universities, streams, delivery modes) + admissions + students/guardians/enrolments + staff + timetable + attendance (incl. offline mobile and online sessions) + fees (one gateway, institute merchant account, reconciliation) + exams/results (basic) + learning resources and assignments + communication + basic reports + audit/consent. Out: library, hostel, transport, inventory, procurement, placement, alumni, helpdesk, events, SSO, public API, dedicated DBs.

---

## 21. Development phases (proposed re-baseline)

```mermaid
flowchart LR
    G0["Phase 0<br/>Approval & governance<br/>(this pack)"] --> G1["Phase 1<br/>Conformance review of<br/>existing code + module specs"]
    G1 --> G2["Phase 2<br/>Foundation remediation<br/>(identity RLS, roles, support grants,<br/>registration, retention rule)"]
    G2 --> G3["Phase 3<br/>Academic model v2<br/>(boards, universities, streams,<br/>medium, delivery modes, enrolment links)"]
    G3 --> G4["Phase 4<br/>Finance<br/>(fees, gateway, reconciliation)"]
    G3 --> G5["Phase 5<br/>Exams & results,<br/>assignments"]
    G4 & G5 --> G6["Phase 6<br/>Reports, hardening,<br/>DR rehearsal, pen test"]
    G6 --> PILOT(("Pilot<br/>3–5 institutes"))
```

| Phase | Exit criteria |
|---|---|
| 0 Approval | Architecture-gate decisions approved and logged |
| 1 Conformance review | Gap list of code vs approved architecture; module specs for existing modules; remediation backlog prioritised; decision on reuse per module |
| 2 Foundation remediation | AC-ISO-1…7 green; roles per DEC-007; registration flow; no auto-delete |
| 3 Academic model v2 | AC-F-02, -03, -04, -08, -10 pass |
| 4 Finance | AC-F-05, -14 pass; reconciliation report correct on test settlement data |
| 5 Exams/learning | AC-F-09, -15 pass |
| 6 Hardening | AC-NF-01…09 met; legal review done; runbooks exist |

Durations are deliberately not stated: they depend on team size (unknown) and the outcome of the conformance review.

---

## 22. Open decisions
All 28 decisions with options and recommendations are in [open-decisions.md](../decisions/open-decisions.md). Those gating any code work:

DEC-001 (existing code), DEC-002 (canonical repo), DEC-003 (tenancy model), DEC-004 (hybrid tier), DEC-005 (identity), DEC-006 (branch term), DEC-007 (roles), DEC-008 (scopes), DEC-009 (isolation hardening), DEC-010 (market), DEC-013 (retention), DEC-015 (academic model), DEC-016 (MVP), DEC-017 (mobile), DEC-018 (stack), DEC-022 (out-of-scope modules), DEC-025 (registration), DEC-026 (organization layer), DEC-027 (offline scope).

---

## 23. Approval checklist

| # | Item | Approved? |
|---|---|---|
| 1 | Governance: existing code frozen and reviewed before reuse (DEC-001 ✅, DEC-002 ✅) | ☑ |
| 2 | Tenancy: shared DB + shared schema + `tenant_id` + RLS, hybrid later (DEC-003 ✅, DEC-004 ✅) | ☑ |
| 3 | Isolation hardening set (DEC-009 ✅) | ☑ |
| 4 | Identity & membership model (DEC-005 ✅) | ☑ |
| 5 | Roles and scopes (DEC-006 ✅, DEC-007 ✅, DEC-008 ✅) | ☑ |
| 6 | Subscription lifecycle with no automatic deletion (DEC-013 ✅, DEC-025 ✅; DEC-014 commercial, open) | ◐ |
| 7 | Academic configuration model (DEC-015 ✅) | ☑ |
| 8 | Module boundaries and data ownership ([component-architecture.md](component-architecture.md)) ✅ approved 2026-12-07 | ☑ |
| 9 | API architecture and OpenAPI plan (§15) ✅ approved 2026-12-07 | ☑ |
| 10 | Security architecture and threat model (§16) ✅ approved 2026-12-07 | ☑ |
| 11 | Deployment, backup and DR targets (§17) ✅ approved 2026-12-07; provider/region DEC-011 open | ◐ |
| 12 | Technology stack (DEC-017 ✅, DEC-018 ✅) | ☑ |
| 13 | MVP scope and acceptance criteria (DEC-016 ✅, DEC-022 ✅) | ☑ |

**STOP.** Implementation does not resume until the user explicitly approves this pack (in whole or with recorded amendments).
