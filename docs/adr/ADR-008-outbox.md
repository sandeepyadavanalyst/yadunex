# ADR-008: Transactional outbox for domain events

- Status: Proposed
- Date: 2026-12-02

## Decision
Services write events to `event_outbox` in the same DB transaction as the state change. A relay publishes them to Celery. Handlers are idempotent (`event_processed`). The envelope carries `tenant_id`, `event_type`, `event_version`, `occurred_at` and `actor`. The same envelope later powers webhooks and analytics.

## Consequences
+ No lost or phantom events (no dual-write problem).
− At-least-once delivery means handlers must be idempotent.
