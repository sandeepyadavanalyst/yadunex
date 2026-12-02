# ADR-007: UUIDv7 primary keys

- Status: Proposed
- Date: 2026-12-02

## Decision
All PKs are UUIDv7, generated in the application. They are globally unique, which is needed for moving tenants between databases, offline mobile creation and merging. Being time-ordered, they keep B-tree locality, unlike UUIDv4. Human-facing business numbers come from the numbering service.

## Alternatives
bigint identity: smaller, but collides across databases and leaks volume (enumeration). UUIDv4: random inserts fragment indexes.
