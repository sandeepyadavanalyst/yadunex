# ADR-005: Permission codes in code; roles, assignments and overrides as tenant data; scoped evaluation

- Status: Proposed
- Date: 2026-12-02

## Decision
Modules declare `module.resource.action` permissions in manifests (synced to `platform_permission`). The 10 brief roles are templates (Super Admin is platform realm). Tenant roles are cloned and editable. Assignments carry scope (institute → campus → org_unit → program → section → subject_offering; self; linked). Resolution: user deny > user allow > role deny > role allow > default deny. Record-level policies translate scopes into query filters. Effective permissions are cached per membership, keyed by `rbac_version`.

## Alternatives considered
A policy language engine (OPA/Cedar). It is powerful, but it adds operational and cognitive overhead. We keep the evaluation behind an `Authorizer` interface so an engine like Cedar could replace it later.
