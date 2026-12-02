# YADUNEX

An enterprise multi-institute Educational ERP SaaS platform.

**Current phase:** Phase 2, Platform Foundation (backend slice 1). The architecture pack is in [docs/00-REVIEW-SUMMARY.md](docs/00-REVIEW-SUMMARY.md); the backend and its tenant-isolation model are described in [backend/README.md](backend/README.md).

Planned repository layout (ADR-010):

```
backend/        Django + DRF modular monolith
apps/web/       Next.js tenant portal
apps/admin/     Next.js platform (Super Admin) console
apps/mobile/    React Native (Expo) app
packages/       api-client, design-tokens, ui, i18n
infra/          Docker, Helm, Terraform
docs/           Architecture & product documentation, ADRs
```
