# ADR-015: "Branch" as the canonical business term

- Status: **Accepted** (2026-12-07, DEC-006, approved by the user)
- Date: 2026-12-07

## Context
`CLAUDE.md` speaks of "branches and campuses"; earlier documents and the existing code use "campus" throughout.

## Decision
- "Branch" is the canonical term in the UI, documentation and new specifications.
- Each tenant may relabel it in its UI (for example "Campus" or "Centre"); the label is a configuration setting.
- In earlier documents (`docs/00`–`docs/14`) "campus" is read as a synonym for branch.
- Physical names in code, APIs and the database (e.g. `campus` tables, `X-Campus-Id`) are decided in the conformance review (DEC-001), with API compatibility in mind.

## Consequences
+ Matches common usage for Indian schools, colleges and coaching institutes.
− Temporary dual terminology until the conformance review settles physical naming.
