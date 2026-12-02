# YADUNEX — Deployment Architecture (Deliverable #18)

## 1. Deployment models

| Model | For | Topology |
|---|---|---|
| **Shared SaaS** (default) | Trial → Professional | Shared Kubernetes cluster, shared PostgreSQL cluster (RLS), shared Redis, shared object storage bucket (tenant prefixes) |
| **Dedicated database** | Enterprise add-on | Shared app tier; tenant-specific PostgreSQL instance via the data-placement router; optional dedicated bucket + KMS key |
| **Dedicated stack** (single-tenant cell) | Custom Enterprise, data residency | Same Helm charts/Terraform deployed as an isolated "cell" in the chosen region/cloud; global identity federation via the central identity service, or a standalone mode |
| **Private cloud / on-prem** | Rare, government | Same container images + Helm charts on the customer's Kubernetes; customer-managed PostgreSQL/Redis/S3-compatible storage (e.g. MinIO); update channel with signed releases |

**Cell architecture readiness:** the platform is deployed as **cells** (a cell = app + DB + Redis + storage). Shared SaaS is "cell-1". When we outgrow one PostgreSQL cluster, we add cell-2 and place new tenants there. A thin global layer (DNS routing, identity, platform console, billing) knows each tenant's cell. Business code does not change.

## 2. Reference topology (shared SaaS, one region)

```mermaid
flowchart TB
    U[Users: web / mobile] --> DNS["DNS<br/>*.yadunex.app + custom domains (CNAME)"]
    DNS --> CDN["CDN + WAF<br/>(static assets, edge rate limits, bot protection)"]
    CDN --> ING["Ingress (Nginx) — TLS termination<br/>wildcard cert + per-custom-domain certs (cert-manager / ACME)"]

    subgraph K8S["Kubernetes cluster (multi-AZ)"]
        ING --> WEBP["web (Next.js SSR) — HPA"]
        ING --> ADMP["admin console (Next.js) — restricted ingress (IP allow-list)"]
        ING --> APIP["api (Django/Gunicorn+Uvicorn workers) — HPA on CPU/RPS"]
        ING --> RT["realtime (Channels/SSE) — HPA"]
        APIP --> PGB["PgBouncer (transaction pooling)"]
        WK["celery workers — queues: default · notify · reports · imports · billing · webhooks<br/>KEDA autoscaling on queue depth"] --> PGB
        BEAT["celery beat (single replica, leader-elected)"]
        OUTB["outbox relay"]
        OTEL["OTel collector (DaemonSet)"]
    end

    PGB --> PGP[("PostgreSQL 16 primary<br/>(managed, Multi-AZ)")]
    PGP --> PGR1[("Read replica — reports/BI")]
    PGP --> WAL[("WAL archive + PITR snapshots<br/>encrypted, cross-region copy")]
    APIP & WK --> RED[("Redis (managed, replicated)<br/>cache · rate limits · broker")]
    APIP & WK --> S3[("Object storage<br/>SSE-KMS, versioning, lifecycle → cold tier")]
    S3 --> S3R[("Cross-region replica bucket")]
    APIP & WK --> SM[("Secrets Manager + KMS")]
    OTEL --> OBS["Metrics (Prometheus) · Logs (Loki) · Traces (Tempo) · Errors (Sentry) · Grafana dashboards & alerts"]
```

Cloud-agnostic by design (Kubernetes + Terraform modules). The provider choice is an open decision. Managed services are preferred (managed PostgreSQL, Redis, object storage, KMS).

## 3. Domain & tenant routing
- `app.yadunex.app`: central login portal with institute picker.
- `{slug}.yadunex.app`: tenant-branded portal (wildcard DNS + wildcard TLS).
- `erp.customer.edu`: custom domain. The tenant adds a CNAME, the platform verifies it via a DNS TXT token, and cert-manager issues the certificate (HTTP-01). The mapping lives in `tenancy_institute_domain`.
- `admin.yadunex.app`: platform console (separate app, separate cookie domain, IP allow-list, MFA).
- `api.yadunex.app`: mobile and integrations (web uses the same-origin `/api` proxy to keep cookies first-party).
- **Host resolution only selects branding and the candidate tenant.** Authorization always validates membership (see architecture doc §5).
- Tenant-specific email: per-tenant sender domains with SPF/DKIM verification; fallback `no-reply@yadunex.app` with the tenant display name.

## 4. Environments

| Env | Purpose | Data |
|---|---|---|
| local | Developer (docker compose: postgres, redis, minio, mailpit) | Seed generator |
| preview | Per-PR ephemeral env (web + api) | Seed |
| dev / integration | Continuous deploy from main | Seed |
| staging | Release candidates, performance tests, UAT | Production-like synthetic volume |
| production | Live | Real |
| dr | Warm standby in a secondary region (infra as code, replicas/backups) | Replicated backups |

## 5. CI/CD

```mermaid
flowchart LR
    PR[Pull request] --> CI1["Lint · types · import boundaries · migration lint"]
    CI1 --> CI2["Unit · service · API · isolation · permission tests (Postgres+RLS)"]
    CI2 --> CI3["OpenAPI diff · TS client build · web/mobile typecheck · Storybook a11y"]
    CI3 --> CI4["SAST · deps · secrets · container scan · SBOM"]
    CI4 --> PREV[Preview env]
    PREV --> MERGE[Merge to main]
    MERGE --> IMG["Build signed images (cosign), push registry"]
    IMG --> DEV[Deploy dev] --> E2E[Playwright + Maestro E2E]
    E2E --> STG["Deploy staging (release tag)"] --> PERF[k6 · ZAP · soak]
    PERF --> APPROVE{Release approval}
    APPROVE --> CAN["Production: migrations (expand) → canary 5% → 50% → 100%"]
    CAN --> POST["Post-deploy checks; contract migrations (contract phase) in next release"]
```

- **Zero-downtime migrations:** expand/contract. Add nullable columns, then backfill in batches via jobs, then add constraints `NOT VALID` → `VALIDATE`, and create indexes `CONCURRENTLY`. A migration linter (django-pg-zero-downtime-migrations or a custom one) blocks unsafe operations.
- **Rollback:** image rollback is instant; schema changes are always backward compatible with the previous release.
- **Mobile releases:** EAS builds; staged store rollout; OTA updates for JS-only fixes, within store policy; a minimum supported app version is enforced via the `/me/context` response (`min_app_version` → force-update screen).
- **Maintenance windows:** scheduled in the platform console, announced in-app T-72 h, with per-tenant maintenance mode for tenant migrations.

## 6. Scaling plan

| Component | Strategy | Trigger |
|---|---|---|
| API / web | HPA (CPU, RPS); stateless | p95 latency / CPU > 60% |
| Workers | KEDA on queue depth; separate queues per workload class; per-tenant concurrency caps via Redis semaphores | queue lag > 30 s |
| PostgreSQL | Vertical scale → read replicas for reports → partitioning (attendance, audit, notifications) → dedicated DB tier → additional cells | CPU > 60% sustained, replication lag, storage |
| Redis | Separate instances for cache vs broker at scale | memory > 70% |
| Object storage | Inherently scalable; lifecycle to infrequent-access tier after 180 days | — |
| Search | Postgres FTS → OpenSearch when search QPS or features require it | search p95 > 300 ms |

## 7. Backup & disaster recovery

| Asset | Mechanism | RPO | Retention |
|---|---|---|---|
| PostgreSQL | Continuous WAL archiving + daily snapshots (PITR), encrypted with KMS, cross-region copies | ≤ 5–15 min | 35 days PITR; monthly snapshots 1 year; yearly 7 years (financial) |
| Object storage | Versioning + cross-region replication + object lock for audit exports | ≈ minutes | Per lifecycle |
| Redis | Not a system of record (cache/broker); the outbox in PG guarantees event recovery | n/a | — |
| Secrets/config | IaC in git + secrets manager replication | — | — |

- **Single-tenant restore:** restore the PITR snapshot to a scratch instance → logical export filtered by `tenant_id` → controlled merge or replace for that tenant (runbook + tooling, tested quarterly).
- **Regional DR:** warm standby region with replicated backups; Terraform-recreated infrastructure; DNS failover. Target RTO ≤ 4 h.
- **Drills:** quarterly restore test (recorded in the platform console "DR posture"); yearly full regional failover game day.

## 8. Observability & operations
- **Golden signals per endpoint and per tenant** (cardinality-safe: per-tenant metrics only for the top-N tenants plus an aggregated bucket; full per-tenant usage goes to `platform_tenant_metrics`).
- SLOs: API availability 99.9%, p95 latency targets, job freshness (notifications < 2 min), payment webhook processing < 1 min. Alerting on burn rates.
- Dashboards: platform health (Super Admin console embeds summaries), DB (pg_stat_statements top queries by tenant), queues, external providers (SMS/payment success rates).
- Audit/security events streamed to a SIEM; alerts for cross-tenant access attempts, mass exports, impersonation start, privilege changes on admin roles.
- Runbooks: incident response, tenant migration, key rotation, provider outage (failover SMS provider), payment reconciliation mismatch.

## 9. Security of the infrastructure
Private subnets for DB/Redis; no public DB endpoints; Kubernetes network policies (namespace isolation, egress allow-lists); workload identity (no static cloud keys); image signing + admission policy (only signed images); CIS-hardened nodes; WAF managed rules; DDoS protection at CDN; least-privilege IAM for object storage (app role restricted to the bucket, tenant-prefix conditions in dedicated setups); KMS key rotation yearly; per-tenant data keys for field encryption; break-glass production access via a just-in-time, audited mechanism.
