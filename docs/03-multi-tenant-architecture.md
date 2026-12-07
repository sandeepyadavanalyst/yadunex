# YADUNEX — Multi-Tenant & System Architecture

Covers deliverables **#3 Multi-Tenant Architecture**, **#4 System Architecture Diagram**, **#5 Tenant Isolation Strategy** and **#6 Platform & Institute Hierarchy**.

---

## 1. Architectural style

**Modular monolith, API-first, multi-tenant (shared database, shared schema, tenant-scoped rows, RLS-enforced), with a data-placement abstraction for dedicated databases.**

Why (summary; see ADR-001, ADR-002):
- A modular monolith gives us one deployable, transactional consistency across modules (for example an admission + invoice + student creation in one transaction), and a low operational cost while the team and product are small.
- Strict module boundaries (manifest, public service interface, event bus, import linting) keep later service extraction cheap.
- The shared schema with `tenant_id` scales to thousands of tenants, unlike schema-per-tenant (migration fan-out, catalog bloat) or DB-per-tenant (cost, ops). RLS gives a database-enforced second wall.

## 2. System architecture diagram (#4)

```mermaid
flowchart TB
    subgraph Clients
        WEB["Web Portal<br/>Next.js + React + TS"]
        ADM["Platform Admin Console<br/>Next.js (separate app/host)"]
        MOB["Mobile Apps<br/>React Native (iOS/Android)"]
        EXT["External integrators<br/>(Public API, R4)"]
    end

    subgraph Edge
        CDN["CDN + WAF"]
        LB["Load balancer / Nginx ingress<br/>TLS, wildcard + custom domains"]
    end

    subgraph App["Application tier (stateless, horizontally scaled)"]
        API["Django + DRF API (/api/v1, /platform/v1)<br/>Middleware: request-id → auth → tenant resolver → entitlement → RBAC"]
        subgraph Modules["Modular monolith — bounded modules"]
            CORE["Platform core:<br/>identity, tenancy, rbac, entitlements,<br/>config, audit, numbering, workflow, files, notify"]
            ACAD["Academic:<br/>academics, admissions, students,<br/>faculty, timetable, attendance, exams, results"]
            FIN["Finance:<br/>fees, payments, procurement, billing"]
            EXTM["Extended:<br/>lms, library, inventory, transport,<br/>hostel, helpdesk, events, placement, alumni"]
            REP["Reports & BI"]
        end
        WS["Realtime gateway<br/>(Django Channels / SSE) — notifications"]
    end

    subgraph Async["Async tier"]
        BROKER[("Redis / broker")]
        WORK["Celery workers<br/>(queues: default, notify, reports, imports, billing)"]
        BEAT["Celery beat / scheduler"]
        OUTBOX["Outbox relay"]
    end

    subgraph Data["Data tier"]
        PG[("PostgreSQL primary<br/>shared tenant DB + RLS")]
        PGR[("Read replicas<br/>reports / analytics")]
        PGD[("Dedicated tenant DBs<br/>(enterprise, optional)")]
        REDIS[("Redis cache<br/>tenant-keyed")]
        OBJ[("Object storage (S3-compatible)<br/>tenant-prefixed keys, SSE-KMS")]
        SEARCH[("Search (Postgres FTS → OpenSearch later)")]
        VAULT[("Secrets manager / KMS")]
    end

    subgraph Integrations
        PAY["Payment gateways"]
        MSG["Email / SMS / WhatsApp"]
        PUSH["FCM / APNs"]
        IDP["SSO IdPs (SAML/OIDC)"]
    end

    subgraph Ops["Observability & ops"]
        OTEL["OpenTelemetry collector"]
        MON["Prometheus/Grafana · Loki · Sentry"]
        BK["Backups: PITR + WAL archive, cross-region"]
    end

    WEB & MOB & EXT --> CDN --> LB --> API
    ADM --> LB
    API --> Modules
    API --> WS
    Modules --> PG & REDIS & OBJ & SEARCH
    Modules -- outbox events --> PG
    OUTBOX --> BROKER --> WORK
    BEAT --> BROKER
    WORK --> PG & PGR & OBJ & MSG & PUSH & PAY
    REP --> PGR
    PAY -- signed webhooks --> LB
    API --> IDP
    API & WORK --> VAULT
    API & WORK --> OTEL --> MON
    PG --> BK
    API -. data placement router .-> PGD
```

### 2.1 Request lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (web/mobile)
    participant MW as Middleware chain
    participant AUTH as AuthN
    participant TEN as Tenant resolver
    participant ENT as Entitlement guard
    participant RBAC as Permission guard
    participant SVC as Module service
    participant DB as PostgreSQL (RLS)

    C->>MW: HTTPS /api/v1/students?campus=… (cookie or bearer)
    MW->>AUTH: validate token (sig, exp, revocation list)
    AUTH-->>MW: user_id, session_id, token.tid (selected institute)
    MW->>TEN: resolve tenant: host → candidate, token.tid → selected
    TEN->>TEN: verify ACTIVE membership(user, tid) [cached 60s, busted on change]
    TEN->>TEN: verify tenant status ≠ deactivated, set read-only if suspended
    TEN->>DB: BEGIN, then set_config('app.tenant_id', tid, true) and app.user_id
    MW->>ENT: module 'students' entitled & enabled (campus)?
    MW->>RBAC: has 'students.student.view' in a scope covering requested campus?
    RBAC->>SVC: call with AccessContext(tenant, membership, scopes, record_policies)
    SVC->>DB: SELECT … WHERE tenant_id=:tid AND campus_id = ANY(:allowed) AND <record policy>
    DB-->>SVC: rows (RLS re-checks tenant_id)
    SVC-->>C: 200 JSON (+ audit for sensitive reads/exports)
    Note over MW,DB: COMMIT (or ROLLBACK on failure). The tenant GUC dies with the transaction.
```

## 3. Platform & institute hierarchy (#6)

> **Note (2026-12-07):** the optional Organization layer is **deferred** (DEC-026 / ADR-019); each institute is its own tenant. "Campus" below means **branch** (DEC-006 / ADR-015).

```mermaid
flowchart TD
    P["PLATFORM (YADUNEX)"] --> SA["Platform users<br/>Super Admin · Support · Billing<br/>(platform realm, no tenant membership)"]
    P --> ORG["Organization (optional)<br/>e.g. Education Trust / Group"]
    ORG --> I1["Institute A (TENANT)"]
    ORG --> I2["Institute B (TENANT)"]
    P --> I3["Institute C (TENANT, no org)"]

    I1 --> IA["Institute administration<br/>roles · config · modules · billing"]
    I1 --> C1["Campus 1"]
    I1 --> C2["Campus 2"]
    I1 --> CN["Campus N"]

    C1 --> OU["Org units (Faculty/School → Department → Sub-unit)"]
    OU --> PR["Programs (B.Tech CSE, Grade 1–12, JEE Batch)"]
    PR --> CL["Class / Year / Semester level"]
    CL --> SEC["Sections / Batches"]
    SEC --> SO["Subject offerings (subject × section × term × faculty)"]
    C1 --> PEOPLE["Students · Faculty · Staff · Guardians (tenant-scoped profiles)"]
    C1 --> OPS["Operations: attendance, timetable, fees, exams, inventory…"]
```

### 3.1 Scope tree for authorization
Every authorization decision is made against a **scope node** in this tree:

```
institute
 └─ campus
     └─ org_unit (department, recursive)
         └─ program
             └─ section (class/batch, within an academic year)
                 └─ subject_offering
self / linked-student (relationship scopes, used for Student & Guardian)
```

A role assigned at a node grants its permissions over that node and **all descendants**. Org units may span campuses (for example an institute-wide "Department of Mathematics"). In that case the org-unit scope is intersected with the user's campus scopes when both exist (see RBAC doc §4).

### 3.2 Inheritance vs override of configuration (institute → campus)
Each configuration key has an institute-level **override mode**:

| Mode | Behaviour |
|---|---|
| `override_allowed` (default) | A campus inherits the institute value unless a campus override exists. |
| `locked` | Only the institute value applies. Existing campus overrides are ignored and new ones are rejected (`409`). |

A setting's definition declares the scopes it supports (`institute`, `campus`). A campus-scoped user can only change values for their own campus. The same idea, a nullable `campus_id` plus resolution rules, applies to configuration-bearing entities such as fee structures.

> Implementation note (Phase 2): the earlier draft listed a third mode, `inherit`. It behaved identically to `locked` for campuses and was dropped to keep the model simple. Recorded in the Phase 2 review.

## 4. Tenant model

| Concept | Table | Isolation key | Notes |
|---|---|---|---|
| Platform | `platform_*` tables | none (global) | Plans, module catalog, permission catalog, role templates, platform users |
| Organization | `organization` | global | Commercial grouping only. Does not own data. |
| Tenant | `institute` | `id` = `tenant_id` | Unit of isolation, subscription, branding, configuration |
| Campus | `campus` | `tenant_id` | Second-level scope |
| Identity | `identity_user` | global | Login credentials ONLY (email/phone hash, password hash, MFA). No tenant PII. |
| Membership | `membership` | `tenant_id` | user × institute, with status. This is the gate to all tenant data. |
| Tenant-owned data | all module tables | `tenant_id` (+ `campus_id` where applicable) | RLS enforced |

### 4.1 Identity vs profile separation (privacy)
- `identity_user` holds the minimal global identity: id, login email, phone, password hash, MFA secrets (encrypted), locale, last login. **Tenant admins cannot browse global users.**
- Each institute stores its own `person_profile` (name as known to that institute, DOB, gender, address, photo, government IDs, and so on) linked to the user via the membership. Two institutes that share a person each see **only their own profile**.
- Invitations match by email/phone: "Invite x@y.com as Guardian". If an identity exists, a new membership is attached after the person accepts. The inviting institute learns nothing about the person's other memberships.

## 5. Tenant isolation strategy (#5)

### 5.1 Defence-in-depth layers

| # | Layer | Mechanism | Fails safe? |
|---|---|---|---|
| L1 | Edge / routing | Host → candidate tenant. Never authoritative. | n/a |
| L2 | Authentication | Token carries `tid` (selected institute) and `mid` (membership), signed. Re-validated against the live membership state every request (cached ≤ 60 s, invalidated on change via pub/sub). | Yes, 401/403 |
| L3 | Tenant context | `TenantContext` set by middleware in a `contextvars.ContextVar`. **Any tenant-scoped query without context raises `TenantContextMissing`** (no silent unscoped queries). | Yes, exception |
| L4 | ORM scoping | All tenant models inherit `TenantScopedModel`. The default manager auto-filters `tenant_id = ctx.tenant_id` and auto-sets it on save. A raw `objects_unscoped` manager exists only for platform jobs and is lint-restricted. | Yes |
| L5 | Database RLS | Every tenant table has `ENABLE` + `FORCE ROW LEVEL SECURITY`, with the policy `tenant_id = current_setting('app.tenant_id')::uuid`. The app DB role is **not** the table owner and has no `BYPASSRLS`. If the GUC is unset, `current_setting(..., true)` returns NULL and the policy matches no rows. | Yes, returns nothing |
| L6 | Referential integrity | Composite FKs `(tenant_id, parent_id) → parent(tenant_id, id)` make cross-tenant references impossible even with bugs. | Yes, constraint error |
| L7 | Caching | All cache keys are built by `tenant_cache_key(ctx, ...)` → `t:{tenant_id}:{module}:{key}`. A direct `cache.get` is lint-banned in module code. | Yes |
| L8 | Background jobs | The Celery task base class `TenantTask` requires `tenant_id` in its headers and re-establishes the context (and RLS GUC) before running. Tasks without tenant context must be declared `@platform_task` explicitly. | Yes |
| L9 | Files | Object keys `tenants/{tenant_id}/{module}/{uuid}`. Access only via short-lived presigned URLs issued after an authorization check. No public buckets. Per-tenant prefix IAM conditions for dedicated tenants. | Yes |
| L10 | Search | Every search document includes `tenant_id`. The search client wrapper always injects a tenant filter (OpenSearch: filtered aliases per tenant). | Yes |
| L11 | Reports/exports | Run as tenant tasks (L8) against the replica with RLS GUC set. The export file is stored under the tenant prefix. The download needs a permission + audit. | Yes |
| L12 | Observability | Logs carry `tenant_id` for tracing, but payload PII is redacted. Error tracking scrubs request bodies. | — |
| L13 | Testing | An automated cross-tenant test suite for every registered endpoint (see Testing §4). RLS policy presence is checked in CI by a migration linter. | Gate |

### 5.2 PostgreSQL RLS implementation

> **PARTLY SUPERSEDED (2026-12-07) by DEC-009 / ADR-014.** The `yadunex_platform` role with `BYPASSRLS` below is withdrawn: no application path may use a role that bypasses RLS. Identity tables additionally get self-row RLS. Current role model: `docs/architecture/architecture-approval-pack.md` §7.2–§7.3.

```sql
-- Roles
CREATE ROLE yadunex_owner NOLOGIN;            -- owns tables, runs migrations
CREATE ROLE yadunex_app LOGIN NOBYPASSRLS;    -- used by API + workers
CREATE ROLE yadunex_platform LOGIN BYPASSRLS; -- platform aggregates only; separate pool, separate code path

-- Per tenant table (generated by a migration operation `EnableTenantRLS("students_student")`)
ALTER TABLE students_student ENABLE ROW LEVEL SECURITY;
ALTER TABLE students_student FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON students_student
  USING      (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
```

Per-request: inside the request transaction, run `SELECT set_config('app.tenant_id', :tid, true)`. The `true` means transaction-local, which makes it safe with **PgBouncer transaction pooling**: the setting cannot leak to the next client of the pooled connection.

Notes:
- **RLS is for tenant isolation only, not RBAC.** Campus and record-level rules live in the service/query layer. RLS for campus would make policies complex and slow, and campus is not a security boundary between *customers*.
- Performance: every tenant table gets a **tenant-leading index** (`(tenant_id, …)`), and `tenant_id` is the first column of most composite indexes so that the RLS predicate is index-assisted.
- Platform-level aggregates (dashboard counts) do NOT bypass RLS in the request path. Nightly/hourly jobs on the `yadunex_platform` role write **aggregated, non-PII** metrics into `platform_tenant_metrics`, and the platform dashboard reads those.

### 5.3 Composite tenant foreign keys
Django (as of 5.x) does not model composite FKs natively. Approach:
1. Each tenant table declares `UNIQUE (tenant_id, id)`.
2. The model keeps a normal `ForeignKey` (for ORM ergonomics), plus a custom migration operation `AddTenantForeignKey` that creates `FOREIGN KEY (tenant_id, x_id) REFERENCES parent(tenant_id, id)`.
3. A CI check verifies that every FK between tenant tables has its composite companion.

### 5.4 Data placement abstraction (shared → dedicated DB)

```mermaid
flowchart LR
    REQ[Request / Task with TenantContext] --> ROUTER{TenantDatabaseRouter}
    ROUTER -->|placement = shared| SHARED[(DB alias 'default')]
    ROUTER -->|placement = dedicated:acme| DED[(DB alias 'tenant_acme')]
    REG[(platform_data_placement<br/>tenant_id → alias, region, status)] --> ROUTER
```

- `platform_data_placement(tenant_id, db_alias, region, storage_bucket, status)` maps tenants to storage.
- The Django DB router picks the alias from the `TenantContext`. All module code uses managers/repositories, never a hard-coded alias.
- A dedicated DB has an **identical schema** (same migrations, RLS still on). Migration of a tenant: freeze writes (maintenance mode for that tenant) → logical copy filtered by `tenant_id` → verify row counts and checksums → flip placement → purge from shared after a grace period.
- Global tables (identity, platform) stay central. Dedicated DBs never contain other tenants' rows.

## 6. Module architecture

### 6.1 Code layout (backend)

```
backend/
  yadunex/
    platform_core/          # cross-cutting, always on
      tenancy/  identity/  rbac/  entitlements/  config/  audit/
      numbering/  workflow/  files/  notify/  events/  privacy/
    modules/
      academics/
        manifest.py         # code, version, depends_on, permissions, features, settings, events, nav
        models.py           # tenant-scoped models
        services/           # business logic (pure-ish, transactional)
        api/                # DRF viewsets/serializers (thin)
        public.py           # PUBLIC interface other modules may import (DTOs + functions)
        events.py           # domain events published
        handlers.py         # subscriptions to other modules' events
        policies.py         # record-level access policies
        migrations/
        tests/
      students/ attendance/ fees/ exams/ ...
    platform_api/           # /platform/v1 — super admin endpoints
  config/ settings/
```

### 6.2 Boundary rules (enforced by `import-linter` contracts in CI)
1. `modules.X` may import `platform_core.*` and `modules.Y.public` only, never `modules.Y.models` or `.services`.
2. The `api` layer is thin: validation + calling services. Business rules live in `services`.
3. Cross-module writes go through public functions or domain events. Cross-module **reads** for reporting go through public query functions or the reporting read models.
4. No module depends on a module that is not listed in its manifest `depends_on` (the linter derives contracts from the manifests).

### 6.3 Domain events & outbox
- Services emit events (`StudentEnrolled`, `FeeInvoicePaid`, `AttendanceMarked`, `ResultPublished`) into an `event_outbox` table **in the same transaction**.
- The outbox relay publishes them to Celery. Handlers are idempotent (`event_id` dedupe table) and run with the tenant context from the event envelope.
- The same events later feed webhooks (R4) and the analytics pipeline.

### 6.4 Cross-cutting platform services used by all modules
`AccessContext` (who/where/what), `require_permission`, `require_feature`, `consume_quota`, `config.get(key, campus=…)`, `numbering.next(sequence_code, scope)`, `workflow.start(definition, subject)`, `files.attach(...)`, `notify.send(template, audience, ...)`, `audit.record(...)`, and `events.publish(...)`.

## 7. Security architecture (summary)

| Concern | Design |
|---|---|
| AuthN | Argon2id; TOTP MFA; OTP login; WebAuthn (R2); SSO (R4). JWT access (EdDSA-signed, 10 min) + opaque rotating refresh tokens stored hashed, with family reuse detection. Web uses a BFF cookie pattern; mobile uses secure storage. |
| AuthZ | Entitlement → module enablement → RBAC (scoped) → record policy. Deny by default. |
| Transport | TLS 1.2+ (1.3 preferred), HSTS preload, secure cookies, certificate automation for custom domains. |
| At rest | Managed-disk encryption; S3 SSE-KMS; field-level envelope encryption (`EncryptedField`) for government IDs, bank details, medical notes, MFA secrets, with a per-tenant data key wrapped by KMS (enables crypto-shredding at offboarding). Blind index (HMAC) for searchable encrypted fields such as an Aadhaar or SSN lookup. |
| Input | DRF serializers with strict schemas; ORM only (raw SQL needs review + parameterization); file-type sniffing; antivirus scan (ClamAV) before files become available; image re-encoding. |
| Output | React auto-escaping; strict CSP with nonces; sanitized rich text (allow-list); `X-Content-Type-Options`, `Referrer-Policy`, frame-ancestors. |
| CSRF | Django CSRF for cookie-auth web; SameSite=Lax/Strict. Bearer mobile is exempt by design. |
| Rate limiting | Per IP, per user, per tenant (plan-based) using a Redis token bucket at the app layer, plus WAF at the edge. Stricter limits on auth endpoints. |
| Secrets | A cloud secrets manager. No secrets in images or env files in the repo. Rotation runbooks. |
| Support access | "Break-glass" impersonation by platform staff needs a reason and an expiry. The tenant admin is notified, a banner shows in the session, every action is audited with `impersonator_id`, and sensitive actions (payments, role changes) are blocked during impersonation. |
| Security events | Failed logins, lockouts, token reuse, cross-tenant attempt (403 with a mismatched tid), privilege escalation attempts and mass exports are sent to the `security_event` table and SIEM alerts. |

## 8. Key architecture decisions (index)

| ADR | Decision |
|---|---|
| ADR-001 | Modular monolith on Django/DRF |
| ADR-002 | Shared DB + shared schema + `tenant_id` + RLS, with a data-placement abstraction |
| ADR-003 | Mobile: React Native (Expo) rather than Flutter, or both |
| ADR-004 | Global identity + per-tenant membership/profile |
| ADR-005 | Permission codes in code, roles as tenant data, scoped assignments |
| ADR-006 | Entitlements separate from RBAC; plan versioning |
| ADR-007 | UUIDv7 primary keys |
| ADR-008 | Transactional outbox for domain events |
| ADR-009 | Money as `NUMERIC(14,2)` + ISO currency; immutable financial documents |
| ADR-010 | Monorepo (backend + web + mobile + shared TS packages) |

See `adr/` for the full records.
