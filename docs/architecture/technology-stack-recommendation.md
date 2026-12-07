# YADUNEX — Technology Stack Recommendation

| Field | Value |
|---|---|
| Version | 1.0 (for user review) |
| Date | 2026-12-07 |
| Status | **Approved 2026-12-07** (DEC-018). Mobile framework approved 2026-12-07 (DEC-017, React Native / Expo); launch market India approved (DEC-010). India integrations (§6) remain DEC-011, DEC-012, DEC-019, DEC-020. |
| Parent | [architecture-approval-pack.md](architecture-approval-pack.md) §18 |

## 1. Context that shapes the choice

1. `CLAUDE.md` requires a modular monolith, PostgreSQL RLS-based isolation, transactions and idempotency. The stack must make **transaction-scoped tenant context** easy and safe.
2. The repository already contains an implementation on **Django + DRF + PostgreSQL + Redis + Celery**, **Next.js** and **React Native (Expo)**, built before approval. Its quality has **not** been verified in this review. Reusing the stack keeps the option to reuse that work after a conformance review; choosing another stack discards it.
3. Target market (assumed India, ASM-001) affects hosting region, payment gateways, SMS regulation (DLT) and languages.
4. Team size is unknown. The existing roadmap assumed about 12 people.

## 2. Evaluation criteria and weights

| Criterion | Weight | Why |
|---|---|---|
| Fit for RLS + transaction-local tenant context | 25% | Core isolation requirement |
| Delivery speed for CRUD-heavy ERP with admin tooling | 20% | 17 capability areas |
| Ecosystem maturity (auth, migrations, OpenAPI, jobs) | 15% | Reduce custom security code |
| Hiring pool (India) | 15% | Sustained development |
| Reuse of existing work | 15% | Code already exists (pending conformance review) |
| Runtime performance at target scale | 10% | 10k concurrent users is moderate; not CPU-bound |

## 3. Backend options

| Option | RLS / tenant context | Delivery speed | Ecosystem | Hiring | Reuse | Performance | Weighted (1–5) |
|---|---|---|---|---|---|---|---|
| **Python: Django + DRF** | 5: request-wide transactions, DB router, custom migration ops | 5: ORM, admin, migrations, serializers | 5 | 5 | 5 | 3 | **4.70** |
| Python: FastAPI + SQLAlchemy | 4: explicit sessions; more hand-built plumbing | 3: no admin/migrations conventions out of the box | 4 | 4 | 2 | 4 | 3.55 |
| TypeScript: NestJS + Prisma/TypeORM | 3: Prisma's connection handling makes per-transaction GUCs awkward; TypeORM workable | 4 | 4 | 5 | 1 | 4 | 3.45 |
| Java: Spring Boot + Hibernate | 4: mature multi-tenancy support | 3: more ceremony | 5 | 4 | 1 | 5 | 3.55 |
| .NET: ASP.NET Core + EF Core | 4: global query filters + interceptors | 4 | 5 | 3 | 1 | 5 | 3.55 |

Scores are the reviewer's judgement and are meant for discussion, not as measurements.

**Recommendation:** Python 3.12+ with **Django 5.x + Django REST Framework**, **drf-spectacular** for OpenAPI 3.1, **Celery** for background work.

Risks and mitigations:
- *Python throughput*: the workload is I/O-bound; horizontal scaling and caching suffice at the stated target (10k concurrent users).
- *ORM bypass*: raw SQL is restricted by lint rules and review; RLS is the backstop.
- *Composite foreign keys not native in Django*: handled by a custom migration operation plus a CI check (already designed).

## 4. Data and infrastructure

| Component | Recommendation | Alternatives | Notes |
|---|---|---|---|
| Database | **PostgreSQL 16+**, managed (Multi-AZ) | — | RLS, partitioning, `ltree`, exclusion constraints, JSONB |
| Connection pooling | **PgBouncer in transaction mode** | Built-in pooler of the managed service | Safe because the tenant GUC is transaction-local |
| Cache / broker | **Redis 7** managed | RabbitMQ for broker if needed | Separate cache and broker instances at scale |
| Object storage | **S3-compatible** with SSE-KMS, versioning | — | Tenant-prefixed keys; private buckets |
| Search | **PostgreSQL full-text search** for MVP | OpenSearch later | Avoid a second datastore in MVP |
| Secrets | Cloud secrets manager + KMS | HashiCorp Vault | No secrets in repo or images |
| Containers / orchestration | Docker images; **managed Kubernetes** at GA | Managed container service (simpler) for pilot | Pilot can start on a simpler container platform; same images |
| IaC | Terraform | Pulumi | — |
| Observability | OpenTelemetry → managed Prometheus/Grafana, Loki or cloud logging, Sentry | Cloud-native suites | PII scrubbing at source |

## 5. Frontend and mobile

| Component | Recommendation | Alternatives considered | Rationale |
|---|---|---|---|
| Institute web portal | **Next.js (App Router), React, TypeScript, Tailwind CSS** | Vite + React SPA; Angular | SSR for public pages, BFF pattern keeps tokens out of JavaScript |
| Platform console | **Separate Next.js app** on its own host | Same app with role gating | Separation of realms (trust boundary TB-3) |
| Mobile | **React Native with Expo (TypeScript)** | Flutter; native | Shares TypeScript API client, types and i18n with web (ADR-003). Flutter would be equally viable technically but shares nothing with the web |
| API client | Generated from OpenAPI into a shared TS package | Hand-written | Contract changes are visible in one PR |
| Monorepo | pnpm workspaces (+ Turborepo) | Polyrepo | ADR-010 |

## 6. India-specific integrations (assumption ASM-001)

| Need | Recommendation | Options to evaluate | Decision |
|---|---|---|---|
| Hosting region | A cloud region in India (e.g. Mumbai) with DR in a second Indian region (e.g. Hyderabad) | AWS (Mumbai `ap-south-1`, Hyderabad `ap-south-2`); GCP (Mumbai, Delhi); Azure (Central India, South India) | DEC-011 |
| Payment gateway (institute fees) | Adapter interface; first provider chosen commercially | Razorpay, Cashfree, PayU, CCAvenue | DEC-012 |
| Payment gateway (SaaS subscription) | Same adapter, platform merchant account; supports recurring mandates (UPI AutoPay / e-mandate) if offered | Same | DEC-012 |
| SMS | Provider supporting **DLT** template registration (TRAI regulation) | MSG91, Gupshup, Twilio (India), Kaleyra | DEC-019 |
| WhatsApp (later) | WhatsApp Business Platform via a BSP | Gupshup, Interakt, Meta Cloud API | DEC-019 |
| Email | Transactional provider with per-tenant domain verification | Amazon SES, SendGrid, Postmark | DEC-019 |
| Push | FCM (Android) + APNs (iOS) via Expo Notifications or direct | — | — |
| Languages | English, Marathi, Hindi (Noto Sans Devanagari) | — | DEC-020 |
| GST invoicing (SaaS) | Tax provider plug-in computing GST; e-invoicing only if turnover thresholds apply (finance to confirm) | — | DEC-010 |

## 7. Engineering tooling

| Area | Recommendation |
|---|---|
| Python tooling | uv, ruff, mypy (strict for new code), pytest, hypothesis, factory_boy, import-linter, bandit |
| JS tooling | pnpm, TypeScript strict, ESLint, Vitest, Playwright (`--trace off` by default), axe |
| Mobile E2E | Maestro |
| API contract | drf-spectacular → OpenAPI 3.1, oasdiff breaking-change check, schemathesis fuzzing |
| Security scanning | pip-audit / npm audit, Trivy, gitleaks, Semgrep; SBOM generation; image signing |
| Migrations | Lint for RLS presence, composite FKs, and unsafe operations (no long locks) |
| Load testing | k6 with a multi-tenant data generator |

## 8. Cost and scalability implications (indicative)

Figures are **order-of-magnitude** guidance for planning, not quotes. Validate with the chosen provider's pricing calculator before budgeting.

| Stage | Footprint | Relative monthly infra cost |
|---|---|---|
| Pilot (≤ 10 tenants, ≤ 10k students) | 1 small managed PostgreSQL (Multi-AZ), small Redis, 2–3 app containers, 1–2 workers, object storage, single region + backups | **Low** (roughly a few hundred US dollars per month) |
| Early growth (≤ 200 tenants, ≤ 300k students) | Larger PostgreSQL + read replica, managed Kubernetes, autoscaled workers, CDN/WAF | **Medium** (low thousands of US dollars per month) |
| Target (1,000 tenants, 2M students, 10k concurrent) | Partitioned high-volume tables, multiple replicas, separate Redis for cache/broker, DR region warm standby | **High** (several thousand US dollars per month and up) |

Scalability notes:
- Shared schema keeps the **marginal cost per tenant near zero**; cost grows with data volume and concurrency, not tenant count.
- The first bottleneck is expected to be attendance and audit write volume; monthly partitioning and summary tables are planned (`docs/07` §8).
- Dedicated databases per enterprise tenant are an add-on with their own cost line, not a default.
- SMS and WhatsApp messages are usually the largest variable cost for Indian school SaaS; quotas and per-tenant metering are therefore mandatory in MVP.

## 9. What would change this recommendation
- A team whose strength is TypeScript or Java, with no Python experience, would shift the backend choice.
- A decision to discard the existing code removes the "reuse" criterion but does not, by itself, change the ranking.
- A hard requirement for per-tenant physical databases from day one would favour a different data-placement design (see approval pack §6).
