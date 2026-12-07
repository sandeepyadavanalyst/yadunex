# YADUNEX — API Architecture (Deliverable #12)

## 1. Principles
1. **One contract for web and mobile.** OpenAPI 3.1 is generated from code (drf-spectacular), versioned and committed. A typed TypeScript client (`packages/api-client`) is generated from it and consumed by both Next.js and React Native.
2. **Resource-oriented REST**, plus explicit **command endpoints** for state transitions (`POST /fee-invoices/{id}:cancel`). We do not PATCH a `status` field.
3. **The server owns tenant context.** No endpoint accepts `tenant_id` in a path, query or body for tenant APIs.
4. **Backward compatibility:** additive changes within a major version; breaking changes need a new major (`/api/v2`) with a ≥ 12-month overlap (mobile apps in the field).
5. **Idempotency** for every non-idempotent write that clients may retry (payments, attendance submission, offline sync): `Idempotency-Key` header, stored 24 h per tenant + user.

## 2. Surface areas

| Base path | Audience | Auth | Notes |
|---|---|---|---|
| `/api/v1/auth/*` | All | Public / session | Login, OTP, MFA, refresh, logout, institute discovery |
| `/api/v1/me/*` | Authenticated user | Session | Profile, memberships, context, sessions, notifications, preferences |
| `/api/v1/<module>/*` | Tenant members | Session + tenant-bound | All tenant business APIs |
| `/api/v1/public/*` | Anonymous | None + rate-limited | Tenant-branded login config, admission application forms, certificate verification, payment return pages |
| `/platform/v1/*` | Platform staff | Platform session (separate cookie, MFA, IP allow-list) | Super Admin console. Separate host `admin.<domain>`. |
| `/webhooks/<provider>/*` | Payment / messaging providers | Signature verification | Idempotent, enqueue-and-ack |
| `/api/ext/v1/*` (R4) | Integrators | Tenant API keys (scoped permissions) / OAuth2 client credentials | Public API subset |

## 3. Authentication flows

### 3.1 Web (BFF cookie pattern)

> **PARTLY SUPERSEDED (2026-12-07) by DEC-009 / ADR-014.** The single web CSRF design is: BFF holds tokens server-side; cookies are httpOnly, `Secure`, `SameSite=Strict`; unsafe requests require a same-origin `Origin` and a custom request header. The `SameSite=Lax` access cookie and readable `yx_csrf` token in step 4 below are not used.
1. `POST /api/v1/auth/login {identifier, password}` → `200 {mfa_required?, memberships:[{institute_id, name, logo, roles_summary}]}`. A short-lived *pre-tenant* session cookie is set.
2. If MFA: `POST /api/v1/auth/mfa/verify`.
3. Tenant selection:
   - If the host is `slug.<domain>` or a custom domain, the server picks that institute, **if the user has an active membership there**. Otherwise it returns 403 `NO_MEMBERSHIP_FOR_HOST`.
   - Central portal: `POST /api/v1/auth/select-institute {institute_id}`. The server validates the membership and issues a tenant-bound session.
4. Cookies: `__Host-yx_at` (access JWT, 10 min, httpOnly, Secure, SameSite=Lax), `__Host-yx_rt` (refresh, path `/api/v1/auth/refresh`, 30 days sliding, 90 days absolute), `yx_csrf` (readable; echoed in the `X-CSRF-Token` header).

### 3.2 Mobile
Same endpoints with `X-Client-Type: mobile`. Tokens are returned in the body and stored in Keychain/Keystore. Biometric unlock gates access to the refresh token locally (biometric readiness). Push token registration: `POST /api/v1/me/devices`.

### 3.3 Institute switching
`POST /api/v1/auth/switch-institute {institute_id}`:
- The server checks that the membership is `active`, the institute is not `deactivated`, and the account is not locked.
- It rotates the session (new `sid` bound to the new `tid`) and returns the new context.
- The client wipes tenant-scoped caches (React Query cache, offline DB partitions are keyed by tenant).
- A forged or unauthorized id → 404 (no existence oracle) + `security_event`.

### 3.4 Access token claims
```json
{ "sub": "user-uuid", "sid": "session-uuid", "tid": "institute-uuid", "mid": "membership-uuid",
  "rv": 42, "amr": ["pwd","otp"], "iat": 1764650000, "exp": 1764650600, "aud": "yadunex-api" }
```
`rv` = rbac_version for cheap cache validation. **Claims are hints, verified against server state** (membership status is cached ≤ 60 s and actively invalidated).

## 4. Request context headers

| Header | Direction | Purpose |
|---|---|---|
| `X-Campus-Id` | req | Active campus filter (validated against the user's allowed campuses; it narrows and never widens) |
| `X-Academic-Year-Id` | req | Default academic year for list endpoints |
| `X-Active-Role` | req | Optional UI hat. Only enforced when the tenant enables strict role switching. |
| `Idempotency-Key` | req | Safe retries |
| `If-Match` | req | Optimistic concurrency (`version` as ETag) |
| `Accept-Language` | req | Localized messages |
| `X-Request-Id` | both | Correlation |
| `X-Api-Deprecation` / `Sunset` | resp | Deprecation signalling |

## 5. Conventions

### 5.1 URLs & naming
- Kebab-case plural resources: `/api/v1/students/students`, `/api/v1/fees/fee-invoices/{id}`, `/api/v1/attendance/sessions`.
- The module prefix mirrors module boundaries, so gateways can route a module to an extracted service later without URL changes.
- Sub-resources for strong ownership: `/students/students/{id}/guardians`.
- Commands: `POST /fees/fee-invoices/{id}:cancel`, `POST /results/batches/{id}:publish`, `POST /students/transfers/{id}:approve`.

### 5.2 Lists
- Pagination: `?cursor=…&limit=50` (cursor) for large and append-heavy sets; `?page=&page_size=` for small admin lists. Response: `{ "data": [...], "page": {"next_cursor": "...", "has_more": true}, "meta": {...} }`.
- Filtering: `?filter[status]=active&filter[section_id]=…&filter[created_at][gte]=2026-01-01`. Each endpoint has an allow-list of filterable fields (django-filter).
- Sorting: `?sort=-created_at,last_name` (allow-listed).
- Sparse fields / expansions: `?fields=id,name&expand=guardians` (allow-listed, permission-checked per expansion).
- Search: `?q=` uses the module's search vector.

### 5.3 Error model (RFC 9457 Problem Details)
```json
{
  "type": "https://docs.yadunex.app/errors/entitlement-limit-reached",
  "title": "Plan limit reached",
  "status": 409,
  "code": "ENTITLEMENT_LIMIT_REACHED",
  "detail": "Your plan allows 500 students. Upgrade to add more.",
  "instance": "/api/v1/students/students",
  "request_id": "01JF…",
  "errors": [ { "field": "admission_no", "code": "unique", "message": "Already exists" } ],
  "meta": { "feature": "limit:max_students", "limit": 500, "current": 500 }
}
```

Stable error codes (excerpt): `AUTH_REQUIRED` 401, `MFA_REQUIRED` 401, `PERMISSION_DENIED` 403, `MODULE_NOT_ENTITLED` 403, `MODULE_DISABLED` 403, `FEATURE_NOT_ENTITLED` 403, `TENANT_READ_ONLY` 403, `NOT_FOUND` 404 (also used for cross-tenant/out-of-scope ids), `VERSION_CONFLICT` 409, `ENTITLEMENT_LIMIT_REACHED` 409, `STATE_TRANSITION_INVALID` 409, `VALIDATION_FAILED` 422, `RATE_LIMITED` 429, `QUOTA_EXHAUSTED` 402.

**Out-of-scope reads return 404, not 403**, to avoid leaking the existence of records in other tenants or campuses.

### 5.4 Dates, money and IDs
- Timestamps are ISO-8601 UTC (`2026-12-02T05:38:00Z`). Dates with no time (attendance date, DOB) are `YYYY-MM-DD` in the campus's local calendar.
- Money: `{"amount": "12500.00", "currency": "INR"}`, as a string decimal.
- IDs are UUID strings. Business numbers (admission_no, receipt_no) are separate fields.

### 5.5 Bulk & async
- Bulk endpoints: `POST /attendance/sessions:bulk-mark` (up to 500 records), `POST /exams/marks:bulk-upsert`. They return per-item results.
- Imports: `POST /imports` (upload) → `GET /imports/{id}` (validation preview with row errors) → `POST /imports/{id}:commit` → job.
- Exports & heavy reports: `POST /reports/runs {report_code, params, format}` → `202 {run_id}` → poll `GET /reports/runs/{id}` or receive a notification → signed download URL (expires in 15 min, audited).

### 5.6 Files
`POST /files:presign {purpose, filename, content_type, size}` → server checks permission, quota and allowed types → returns `{upload_url, file_id}` (direct-to-object-storage PUT) → `POST /files/{id}:complete` → AV scan job → status `clean`, and the file can then be attached. Downloads are `GET /files/{id}/download` → 302 to a short-lived signed URL after an authorization check.

### 5.7 Offline sync (mobile)

> **Narrowed (2026-12-07) by DEC-027 / ADR-020:** offline capture is limited to attendance; offline drafts of assignment submissions are not in scope. Read caches as listed below remain.
- Scope (R1): attendance marking, drafts of assignment submissions, and cached read models (timetable, own profile, recent notifications, results).
- Pattern: the client generates `client_mutation_id` (UUIDv7) and the server applies it idempotently. The server is authoritative. Conflicts (for example an attendance session already marked by another teacher) return `409` with the server state, and the app shows a resolution UI. Writes are rejected if they fall outside the edit window or the permission was revoked since.
- Delta reads: `GET /sync/timetable?since=<server_cursor>`.

## 6. Context endpoint (drives dynamic UI)
`GET /api/v1/me/context`

```json
{
  "user": { "id": "…", "display_name": "A. Kumar", "locale": "en-IN" },
  "institute": { "id": "…", "name": "Sunrise Group of Schools", "branding": {"logo_url": "…", "primary_color": "#1E40AF"},
                 "status": "active", "read_only": false, "timezone": "Asia/Kolkata", "currency": "INR" },
  "memberships": [ { "institute_id": "…", "name": "…", "logo_url": "…" } ],
  "campuses": [ { "id": "…", "name": "North Campus" } ],
  "academic_years": [ { "id": "…", "label": "2026-27", "is_current": true } ],
  "roles": [ { "assignment_id": "…", "role": "Coordinator", "scope": {"type": "campus", "id": "…", "name": "North"} } ],
  "modules": { "attendance": {"enabled": true}, "lms": {"enabled": false, "entitled": false} },
  "features": { "attendance.qr_marking": true },
  "permissions": [ "students.student.view", "attendance.record.create", "…" ],
  "navigation": [ { "key": "students", "label": "Students", "path": "/students", "icon": "users", "children": [] } ],
  "rbac_version": 42, "config_version": 17
}
```
Permissions here are **scope-agnostic** booleans for UI rendering. Scope enforcement always happens on the server.

## 7. Webhooks (outbound, R4) & events
- Tenant-configured endpoints subscribe to event types (`student.enrolled`, `fee.payment.succeeded`, `result.published`).
- Delivery: at-least-once, HMAC-SHA256 signature header (`Yadunex-Signature: t=…,v1=…`), exponential retry for 24 h, dead-letter, replay UI.
- The payload envelope is the same as the internal domain events (versioned).

## 8. Rate limiting

| Bucket | Default |
|---|---|
| Per IP, unauthenticated (auth, public endpoints) | 20 req/min login, 5 OTP sends/15 min |
| Per user | 120 req/min burst 60 |
| Per tenant | From entitlement `api_requests_per_min` |
| Exports per user | 10 concurrent runs |
Headers: `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset` (IETF draft).

## 9. Example endpoint catalog (R1, abridged)

| Method & path | Permission | Notes |
|---|---|---|
| `GET /api/v1/academics/academic-years` | `academics.academic_year.view` | |
| `POST /api/v1/academics/sections` | `academics.section.create` | Scope: campus |
| `GET /api/v1/students/students` | `students.student.view` | Record policy: scope + taught sections + self/linked |
| `POST /api/v1/students/students` | `students.student.create` | Consumes `limit:max_students` |
| `POST /api/v1/students/transfers` | `students.transfer.create` | Starts workflow |
| `POST /api/v1/students/transfers/{id}:approve` | `students.transfer.approve` | |
| `GET /api/v1/attendance/sessions?section_id=&date=` | `attendance.record.view` | |
| `POST /api/v1/attendance/sessions` | `attendance.record.create` | Idempotency-Key required |
| `GET /api/v1/attendance/students/{id}/summary` | `attendance.record.view` | |
| `POST /api/v1/fees/fee-structures/{id}:approve` | `fees.structure.approve` | SoD |
| `POST /api/v1/fees/fee-invoices:generate` | `fees.invoice.create` | Async for > 200 students |
| `POST /api/v1/fees/payments` (offline) | `fees.payment.create` | Issues a receipt |
| `POST /api/v1/fees/payments:checkout` (online) | `fees.invoice.view` (own/linked) | Returns gateway order |
| `POST /webhooks/payments/{provider}` | signature | Confirms payment, allocates, receipts |
| `GET /platform/v1/tenants` | `platform.tenant.view` | Platform realm |
| `POST /platform/v1/tenants/{id}:suspend` | `platform.tenant.update` | Reason required |

## 10. API governance
- Contract tests: CI fails if the generated OpenAPI changes in a breaking way (oasdiff) without a version bump.
- Each endpoint declares `module`, `permission(s)`, `scope resolver` and `audit level` in code. A meta-test fails if any tenant endpoint lacks them.
- API docs: Redoc for the internal contract, with a public portal for `/api/ext` (R4).
