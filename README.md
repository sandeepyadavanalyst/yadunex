# YADUNEX

An enterprise multi-institute Educational ERP SaaS platform.

**Current phase:** Phase 1, Product Discovery & Architecture. No application code exists yet. Start with [docs/00-REVIEW-SUMMARY.md](docs/00-REVIEW-SUMMARY.md), which indexes all 18 architecture deliverables and lists the gaps and open decisions that need review.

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
