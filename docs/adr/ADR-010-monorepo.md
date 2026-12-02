# ADR-010: Monorepo

- Status: Proposed
- Date: 2026-12-02

## Decision
A single repository with `backend/` (Python, uv/pip-tools), `apps/web`, `apps/admin`, `apps/mobile` and `packages/*` (pnpm workspaces + Turborepo). The OpenAPI schema is generated from the backend, and the TS client is regenerated in the same PR, so contract changes are atomic and reviewed together.

## Alternatives
Polyrepo: independent cadence, but contract drift between API and clients becomes likely.
