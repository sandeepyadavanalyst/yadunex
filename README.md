# YADUNEX

An enterprise multi-institute Educational ERP SaaS platform.

**Current phase:** Phase 5, People Management (admissions, students, guardians, faculty and staff, and the mobile app shell). Phases 2–4 are merged. The architecture pack is in [docs/00-REVIEW-SUMMARY.md](docs/00-REVIEW-SUMMARY.md); phase status is in [docs/12-development-roadmap.md](docs/12-development-roadmap.md) §2; the backend and its tenant-isolation model are described in [backend/README.md](backend/README.md).

Repository layout (ADR-010):

```
backend/        Django + DRF modular monolith
apps/web/       Next.js tenant portal
apps/admin/     Next.js platform (Super Admin) console
apps/mobile/    React Native (Expo) app
packages/       api-client, design-tokens, ui, i18n
infra/          Docker, Helm, Terraform
docs/           Architecture & product documentation, ADRs
```

## Running locally

```bash
docker compose up -d                                    # PostgreSQL (roles bootstrapped), Redis, Mailpit
cd backend && uv sync && uv run python manage.py migrate --database owner
uv run python manage.py create_platform_admin you@example.com
uv run python manage.py runserver                       # API on :8000
pnpm install
pnpm dev:admin                                          # Super Admin console on :3001
pnpm dev:web                                            # Institute web portal on :3000
EXPO_PUBLIC_API_URL=http://<your-LAN-IP>:8000 pnpm --filter @yadunex/mobile start   # mobile app (Expo)
```

| App | Path | Notes |
|---|---|---|
| Institute web portal | `apps/web` | Login with MFA, institute switching, campus selector, navigation built from permissions, campuses, users and roles, settings with campus overrides, modules, audit log |
| Platform console | `apps/admin` | Separate app and session; MFA enrolment is mandatory; onboarding, suspend, activate and deactivate, module catalog, platform audit |
| Shared packages | `packages/*` | `api-client` (typed client + BFF that keeps tokens in httpOnly cookies), `ui`, `design-tokens` |

Both apps use a **backend-for-frontend**: the browser talks only to its own app origin. Tokens live in httpOnly, SameSite=Strict cookies and are never readable by JavaScript. Unsafe requests need a same-origin `Origin` and the `X-YX-Requested` header.

Full-stack end-to-end test (fresh database, all three servers, real browser): `pnpm e2e`.
