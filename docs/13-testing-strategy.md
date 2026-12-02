# YADUNEX — Testing Strategy (Deliverable #17)

## 1. Objectives
1. **Prove tenant isolation continuously**, not once.
2. Prove that permissions and entitlements are enforced server-side on every endpoint.
3. Protect financial and academic correctness (money, marks, grades, attendance percentages).
4. Keep the API contract stable for mobile clients in the field.
5. Catch performance regressions before production.

## 2. Test pyramid & tooling

| Level | Scope | Tooling | Gate |
|---|---|---|---|
| Static | Types, lint, import boundaries, security lint, migration lint (RLS + composite FK present, no unsafe ops) | mypy, ruff, import-linter, bandit, semgrep, custom `manage.py lint_migrations`; ESLint, tsc | PR |
| Unit | Pure domain logic (grade computation, fee proration, numbering patterns, permission resolution) | pytest, hypothesis (property-based) | PR |
| Service/integration | Services with a real PostgreSQL (RLS on), Redis | pytest + testcontainers, factory_boy | PR |
| API | Endpoints: auth, permissions, validation, error model | pytest + DRF APIClient; schemathesis (OpenAPI fuzzing) | PR |
| **Isolation suite** | Auto-generated cross-tenant and cross-campus tests for every endpoint | Custom harness (§4) | PR (blocking) |
| Contract | OpenAPI breaking-change detection; generated client compiles in web & mobile | oasdiff, tsc | PR |
| Web E2E | Critical journeys per role | Playwright (`--trace off` by default) | Merge to main + nightly |
| Mobile E2E | Login, switch institute, attendance offline/online, pay fees, submit assignment | Maestro or Detox on emulators | Nightly + release |
| Accessibility | Components and key pages | axe (Storybook + Playwright) | PR |
| Performance | Load, soak, spike | k6 with multi-tenant data generator | Weekly + pre-release |
| Security | DAST, dependency/container scan, secrets scan, pen-test | OWASP ZAP, pip-audit/npm audit, Trivy, gitleaks; external pen-test | PR (scans) / pre-GA (pen-test) |
| DR | Backup restore, PITR, single-tenant restore, region failover | Runbook drills | Quarterly |
| UAT | Pilot institutes per segment | Scripted scenarios + exploratory | Pre-release |

## 3. Test data
- A deterministic seed generator builds **N tenants × M campuses** of different templates (K-12, College, Coaching) with realistic volumes. It is used for local development, E2E and performance.
- Production data is never used in lower environments. Anonymized snapshots are allowed only via a vetted anonymization pipeline (R3+).

## 4. Tenant & campus isolation suite (critical)
Harness behaviour:
1. Fixture: two tenants **A** and **B**, each with two campuses, plus users with every default role in each. Tenant A also has a **shared user** who is a member of both A and B with different roles.
2. Introspect the URL router + OpenAPI. For every tenant endpoint and HTTP method:
   - Create a resource in **B** (via factories registered per serializer/model).
   - As a user of **A** with full permissions: `GET/PUT/PATCH/DELETE/commands` on B's resource id → **must be 404**. List endpoints must not contain B's ids. Search must not return B's records. Exports must not contain B's rows.
   - Supply `tenant_id` of B in body/query → ignored or rejected; the created resource belongs to A.
   - Reference B's ids as foreign keys in A's create payloads (for example `section_id` from B) → **must fail** (422/404).
   - Shared user with A-session token tries B ids → 404. A forged switch to an institute without membership → 404 + security event.
3. Campus variant: a campus-scoped user of campus A1 vs resources in A2 → 404 on detail, absent from lists, rejected as FK references.
4. **DB-level tests:** with the `yadunex_app` role and no GUC set, `SELECT count(*)` on every tenant table returns 0. With GUC = A, B's rows are invisible and inserts with `tenant_id = B` fail `WITH CHECK`.
5. Async: a Celery task enqueued in A's context cannot read B's data. A task without tenant context raises an error.
6. Cache: the same cache key name in A and B resolves to different entries.
7. Files: A cannot obtain a presigned URL for B's object key. Object keys always start with the tenant prefix.
8. A meta-test fails the build if a new endpoint is not covered (missing factory registration).

## 5. Permission & entitlement matrix tests
- Generated from the permission catalog: for each endpoint's declared permission, test (no permission → 403), (permission at a non-covering scope → 404/403), (permission at a covering scope → 2xx), (deny override → 403).
- Entitlements: module not entitled → 403 `MODULE_NOT_ENTITLED`; limit reached → 409; suspended tenant → writes 403 `TENANT_READ_ONLY` and reads 200.
- Concurrency test for quotas: 50 parallel creates at limit − 1 → exactly one succeeds.

## 6. Domain correctness
- **Finance:** property-based tests for allocation (Σ allocations = payment; balances never negative unless overpayment is allowed and recorded as a credit); idempotent webhook processing (replaying the same event 10× → one payment); gap-free numbering under concurrency; reversal flows produce balanced documents; rounding rules per currency.
- **Academics:** golden-file tests for result computation per grading scheme (marks, letter, GPA/CGPA, best-of-N, weighted components, grace marks); attendance percentage with holidays, late codes, condonation; promotion rules.
- **Config:** resolution order (campus override / locked / effective_from) property tests.
- **Workflows:** state machines are tested for all valid and invalid transitions.

## 7. Performance targets & scenarios

| Scenario | Load | Target |
|---|---|---|
| Morning attendance spike | 5,000 faculty submitting 40-student sections within 15 min across 300 tenants | p95 < 500 ms, 0 errors |
| Fee due-date rush | 2,000 concurrent online payments + webhooks | p95 checkout < 800 ms; no double-allocation |
| Result publication | 50k students' results published by 20 tenants simultaneously, notifications fan-out | Publish job < 5 min; push delivery < 10 min |
| Mixed steady state | 10k concurrent users, realistic mix | p95 read < 300 ms, write < 500 ms; DB CPU < 60% |
| Noisy neighbour | One tenant running heavy exports + 10× API | Other tenants' p95 degrades < 10% |
| Soak | 8 h steady state | No memory growth; no connection leaks |

## 8. Release quality gates
- All blocking suites green; coverage thresholds met; no critical/high vulnerabilities; OpenAPI non-breaking (or versioned); migrations reviewed for lock safety (no long `ACCESS EXCLUSIVE` locks on big tables, using the expand/contract pattern).
- Staging soak with production-like data for 24 h before a production release (major releases).

## 9. Requirement traceability
Tests carry `@pytest.mark.req("FR-…")`. A CI report lists each SRS requirement with its covering tests, and fails for MUST requirements of the current release that have no tests.
