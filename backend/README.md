# YADUNEX backend

Django + DRF **modular monolith** (ADR-001) with multi-tenancy enforced at the database by PostgreSQL row-level security (ADR-002).

## Quick start

```bash
docker compose up -d                       # postgres (roles bootstrapped by infra/postgres/init.sql), redis, mailpit
cd backend
uv sync
uv run python manage.py migrate --database owner   # migrations ALWAYS run as the table-owner role
uv run python manage.py create_platform_admin you@example.com
uv run python manage.py runserver
```

Run the tests (a real PostgreSQL is required, and RLS is genuinely enforced):

```bash
uv run pytest
```

## How tenant isolation works (read this before writing a module)

| Layer | Where | What it does |
|---|---|---|
| Session | `identity/authentication.py` | Verifies the token **and** the live session, then re-checks the user's **active membership** in the selected institute on every request. The token's `tid` is only a hint. |
| Context | `common/context.py` | Sets a `ContextVar` and the transaction-local PostgreSQL settings `app.tenant_id` / `app.user_id`. |
| ORM | `common/models.py` | `TenantScopedModel.objects` filters by tenant and **raises** without a context. `save()` refuses cross-tenant writes. |
| Database | `common/migration_ops.py` | `EnableTenantIsolation` adds `ENABLE` + `FORCE ROW LEVEL SECURITY`, the policy, `UNIQUE(tenant_id, id)` and **composite tenant foreign keys**. |
| Roles | `infra/postgres/init.sql` | Runtime role `yadunex_app` is not the table owner and has `NOBYPASSRLS`. The audit log is INSERT/SELECT only. |
| Tests | `tests/isolation/` | Database-level RLS checks on every tenant table, plus a cross-tenant attack harness over every tenant endpoint. A meta-test fails when a new endpoint or table is not covered. |

### Adding a module
1. Create `yadunex/modules/<code>/` as a Django app with a `manifest.py` (replace its placeholder in `yadunex/modules/catalog.py`): dependencies, permissions (`<code>.<resource>.<action>`), settings and navigation.
2. Tenant models inherit `TenantScopedModel`. Add `EnableTenantIsolation("<model>")` to the migration (and re-run it after adding foreign keys).
3. Views inherit `TenantViewSet` / `TenantAPIView`. Set `module_code`, `permission_map` and `campus_field`.
4. Write mutations in `services.py` and call `audit.record(...)`.
5. Register the endpoints in `tests/isolation/test_cross_tenant_api.py` (the meta-test enforces this).

## Layout

```
config/                      settings (base/dev/test/prod), urls
yadunex/platform_core/
  common/                    context, base models, RLS migration op, errors (RFC 9457), base views, manifests
  tenancy/                   institutes, campuses, memberships, person profiles, onboarding, invitations
  identity/                  users, sessions, refresh-token rotation, TOTP MFA, platform staff
  rbac/                      permission catalog, role templates, roles, scoped assignments, overrides, authorizer
  configuration/             versioned settings with institute → campus inheritance and locking
  audit/                     hash-chained tenant audit log, platform audit log
  modules/                   module catalog, per-tenant enablement with dependency checks
yadunex/platform_api/        /platform/v1 — Super Admin console API
yadunex/modules/catalog.py   the 34-module product catalog (placeholders until each module ships)
yadunex/api_v1.py            /api/v1 — the tenant API shared by web and mobile
```
