# ADR-001: Modular monolith on Django + DRF

- Status: **Accepted** (2026-12-07, DEC-018, approved by the user; modular monolith also mandated by `CLAUDE.md` §10)
- Date: 2026-12-02

## Context
34 functional modules, a small founding team, strong cross-module transactional needs (admission → student → invoice), and an explicit instruction to avoid premature microservices.

## Decision
A single deployable Django project organized as bounded modules (one Django app per module). Each module has a manifest, a `public.py` interface and domain events. Boundaries are enforced with import-linter contracts generated from manifests. Separate process types (api, workers, beat, realtime) all run from the same codebase/image.

## Alternatives considered
| Option | Pros | Cons |
|---|---|---|
| Microservices from day one | Independent scaling/deploys | Distributed transactions, ops cost, slower delivery, premature boundaries |
| Unstructured monolith | Fastest start | Coupling makes later extraction and per-tenant module toggling painful |

## Consequences
+ Simple ops, ACID across modules, fast delivery.
+ Clean extraction path: module URL prefixes, events and public interfaces are already service-shaped.
− Requires discipline. CI boundary enforcement is mandatory.
