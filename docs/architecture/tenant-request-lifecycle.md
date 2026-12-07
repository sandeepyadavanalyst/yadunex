# YADUNEX — Tenant Request Lifecycle

| Field | Value |
|---|---|
| Version | 1.0 (for user review) |
| Date | 2026-12-07 |
| Status | **Approved 2026-12-07** (approval pack §23 item 9–10). |
| Parent | [architecture-approval-pack.md](architecture-approval-pack.md) §8, §10 |
| Builds on | `docs/03` §2.1, §5; `docs/09` §3; `backend/README.md` (as-built description, not verified) |

## 1. Invariants

These rules hold for every request, job and file access. They are the acceptance criteria for the tenant-isolation design.

| ID | Invariant |
|---|---|
| INV-1 | Tenant context is derived **only** from an authenticated session bound to an **active membership**, re-validated on every request. |
| INV-2 | A tenant ID in a URL, header, body, host name, token claim or cookie is a **hint**, never proof of authorization. |
| INV-3 | Every tenant-scoped database statement runs inside a transaction in which `app.tenant_id` is set with `set_config(…, true)` (transaction-local). |
| INV-4 | With no tenant context, tenant-scoped queries fail (application raises; RLS returns zero rows and rejects writes). |
| INV-5 | Out-of-tenant and out-of-scope object IDs return **404**, never 403, so existence is not disclosed. |
| INV-6 | Background jobs carry `tenant_id` in their envelope and re-establish context and the GUC before touching data. |
| INV-7 | Files, exports, cache keys and search documents are namespaced by tenant; downloads require an authorization check at request time. |
| INV-8 | Platform staff have no tenant membership; tenant data access requires an active, tenant-visible support access grant. |

## 2. Tenant resolution sources

| Source | Used for | Trusted for authorization? |
|---|---|---|
| Host name (`{slug}.<domain>`, verified custom domain) | Branding, login page, preferred tenant | **No** |
| Session / token `tid` claim | Which membership the session is bound to | **No**: re-checked against live membership |
| Membership record (server) | Tenant context | **Yes**, when status is `active` and tenant state permits |
| Request body / query `tenant_id` | Never accepted on tenant APIs | Rejected or ignored |
| Webhook payload reference | Locate the internal record (e.g. payment) whose owner tenant is known | Context comes from the stored record, after signature verification |
| Public admission form URL (`slug`) | Which tenant receives an anonymous application | Grants no read access; write-only into that tenant's intake |

## 3. Web request (institute portal, BFF pattern)

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant BFF as Web app BFF (same origin)
    participant API as API process
    participant AUTH as Authentication
    participant TCR as Tenant context resolver
    participant G as Guards (state, entitlement, permission)
    participant S as Module service
    participant DB as PostgreSQL (RLS)

    B->>BFF: HTTPS request with httpOnly session cookie
    Note over B,BFF: Unsafe methods: Origin must match and custom header must be present
    BFF->>API: Forward with access token (server-side only)
    API->>AUTH: Verify token signature, expiry, session not revoked
    AUTH-->>API: user_id, session_id, hinted tid, mid
    API->>TCR: Resolve context(user, hinted tid)
    TCR->>TCR: Membership(user, tid) is ACTIVE? (cache, invalidated on change)
    TCR->>TCR: Tenant state allows access? (active / read-only / blocked)
    alt no active membership or tenant blocked
        TCR-->>B: 401/403 (session) or 404 (resource), security event
    end
    TCR->>DB: BEGIN, set_config('app.tenant_id', tid, true), set_config('app.user_id', uid, true)
    API->>G: Tenant state guard (read-only blocks writes)
    API->>G: Module entitled and enabled (for branch)?
    API->>G: Permission at a scope covering the target?
    G->>S: Call with AccessContext
    S->>DB: Query with tenant filter + scope/record policy filter
    DB-->>S: Rows (RLS re-checks tenant)
    S->>DB: Audit record (mutations, sensitive reads, exports)
    S-->>B: Response
    Note over API,DB: COMMIT or ROLLBACK. The GUC ends with the transaction.
```

### 3.1 Guard order and error codes

| Step | Guard | Failure | HTTP |
|---|---|---|---|
| 1 | Authentication | No/invalid session | 401 `AUTH_REQUIRED` |
| 2 | MFA requirement (role- or tenant-policy) | Step-up needed | 401 `MFA_REQUIRED` |
| 3 | Membership active | Not a member / suspended | 403 at session level; 404 for object URLs |
| 4 | Tenant state | Blocked (deactivated) | 403 `TENANT_UNAVAILABLE` |
| 5 | Tenant read-only (suspended) | Write attempted | 403 `TENANT_READ_ONLY` |
| 6 | Module entitlement / enablement | Not entitled / disabled | 403 `MODULE_NOT_ENTITLED` / `MODULE_DISABLED` |
| 7 | Permission (scoped) | Missing permission | 403 `PERMISSION_DENIED` (collection) / 404 (object) |
| 8 | Record policy | Outside scope | 404 `NOT_FOUND` |
| 9 | Quota | Limit reached | 409 `ENTITLEMENT_LIMIT_REACHED` |

## 4. Login and institute selection

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant API as API
    participant ID as Identity
    participant TEN as Tenancy

    U->>API: POST /auth/login (identifier, password)
    API->>ID: Verify credentials (rate limit per IP + per account, lockout)
    ID-->>API: OK (MFA required?)
    opt MFA
        U->>API: POST /auth/mfa/verify
    end
    API->>TEN: List ACTIVE memberships for user (own rows only)
    alt Host names a tenant and user is a member
        API-->>U: Session bound to that tenant
    else Several memberships
        API-->>U: Unbound session + institute list (names, logos only)
        U->>API: POST /auth/select-institute (institute_id)
        API->>TEN: Re-check membership ACTIVE
        API-->>U: New session bound to tenant (rotated)
    else Forged or foreign institute_id
        API-->>U: 404 + security event
    end
```

**Institute switching** creates a new session bound to the new membership and retires the old refresh token. Clients wipe tenant-scoped caches (web query cache; mobile offline stores are partitioned by tenant).

## 5. Mobile request
Identical to §3 except:
- Tokens are bearer tokens held in the device's secure storage; there is no BFF.
- CSRF does not apply (no ambient credentials); the `Origin` check is replaced by token binding to the session and device.
- Offline attendance submissions carry a client operation ID; the server applies them idempotently and re-checks the membership, permission and edit window **at sync time**, not at capture time.

## 6. Background job lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant S as Service (in request transaction)
    participant OB as Outbox table
    participant R as Outbox relay
    participant Q as Broker
    participant W as Worker (TenantTask)
    participant DB as PostgreSQL (RLS)

    S->>OB: INSERT event {tenant_id, type, payload, actor} (same transaction)
    Note over S,OB: Commit makes state change and event durable together
    R->>OB: Poll unpublished events
    R->>Q: Publish with tenant_id header
    Q->>W: Deliver
    W->>W: Require tenant_id header, load tenant state (skip if blocked per policy)
    W->>DB: BEGIN, set_config('app.tenant_id', tid, true)
    W->>DB: Idempotency check (handler, event_id)
    W->>DB: Work + mark processed
    W->>DB: COMMIT
```

Rules:
- A task without `tenant_id` fails unless explicitly declared a **platform task**. Platform tasks that need tenant data iterate tenants and open a tenant context per tenant; they do **not** use a role that bypasses RLS.
- Per-tenant concurrency caps protect other tenants from heavy jobs (imports, exports, report runs).
- Retries are safe because handlers are idempotent.

## 7. File upload and download

| Step | Upload | Download |
|---|---|---|
| 1 | Client requests presign with purpose, name, type, size | Client requests `/files/{id}/download` |
| 2 | Server checks permission, entitlement, storage quota, allowed types | Server resolves the file through the owning record and checks permission on **that record** |
| 3 | Server returns a short-lived upload URL for key `tenants/{tenant_id}/{module}/{uuid}` | Server returns a short-lived signed URL (minutes), audited for sensitive classes |
| 4 | Client uploads directly; calls `complete` | — |
| 5 | Content-type sniffing and malware scan; file usable only when `clean` | — |

## 8. Exports and reports
1. A report run is created in the user's tenant context with its parameters and the user's scopes.
2. A tenant task executes it on the read replica with the GUC set; scope filters are applied as in the API.
3. Output is written under the tenant prefix with a classification; personal fields are masked unless the user holds the corresponding sensitive-view permission.
4. Download follows §7 with an audit record. Files expire automatically.

## 9. Payment webhook (no user session)

```mermaid
sequenceDiagram
    autonumber
    participant GW as Payment gateway
    participant API as /webhooks/{provider}
    participant DB as PostgreSQL
    participant W as Worker

    GW->>API: POST event (signature header)
    API->>API: Verify signature with the merchant's webhook secret, reject on failure
    API->>DB: Store raw event keyed by provider event ID (unique), duplicate → 200 no-op
    API-->>GW: 200 quickly (enqueue-and-ack)
    W->>DB: Look up gateway transaction by provider order ID → tenant_id
    W->>DB: BEGIN, set GUC to that tenant
    W->>DB: Fetch status from gateway API (do not trust payload amounts alone)
    W->>DB: Mark payment succeeded, allocate, issue receipt (gap-free), outbox event
    W->>DB: COMMIT
```

## 10. Platform console request
- Separate host, app, cookie and session; MFA mandatory; IP allow-list recommended.
- `/platform/v1` APIs use platform permissions (`platform.*`) evaluated by a separate guard.
- Platform views read **platform tables** (tenants, subscriptions, invoices) and **aggregated metrics**. They do not read tenant business tables.
- Support access: a Support Administrator requests a grant (tenant, reason, ticket, read-only or limited, expiry ≤ 8 hours). Approval per policy; tenant admins are notified and can see and revoke it. Actions run as a tenant-context session flagged as `impersonator`, audited, with sensitive operations (payments, role changes, exports) blocked.

## 11. Failure modes

| Failure | Expected behaviour |
|---|---|
| GUC not set (bug) | RLS returns zero rows; inserts fail `WITH CHECK`; ORM raises `TenantContextMissing` |
| Pooled connection reused | Transaction-local GUC already cleared at commit/rollback |
| Membership revoked mid-session | Next request (after cache invalidation, target < 5 s, maximum 60 s) is rejected; sessions for that membership are revoked |
| Tenant suspended mid-session | Writes return `TENANT_READ_ONLY`; reads continue; fee payments by guardians follow policy (DEC-013) |
| Job with missing tenant header | Task fails and alerts; nothing runs unscoped |
| Cache key collision | Impossible by construction (`t:{tenant_id}:…` prefix) |
| Webhook replay | Unique provider event ID makes it a no-op |
| Offline sync after permission revoked | Rejected per item with reason; device shows conflict |
