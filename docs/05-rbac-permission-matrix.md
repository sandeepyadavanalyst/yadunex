# YADUNEX — Dynamic Role & Permission Matrix (Deliverable #8)

## 1. Model overview

```mermaid
flowchart LR
    PC["Permission catalog<br/>(code-defined: module.resource.action)"] --> RT["Platform role templates<br/>(10 defaults + segment packs)"]
    RT -- cloned at onboarding --> R["Tenant roles<br/>(editable, custom roles)"]
    R --> RP["role_permission<br/>(effect: allow / deny)"]
    U["identity_user"] --> M["membership (user × institute)"]
    M --> RA["role_assignment<br/>(membership × role × scope node, valid_from/to)"]
    R --> RA
    M --> UO["user_permission_override<br/>(allow/deny × scope, expiry)"]
    RA & UO --> EP["Effective permission set<br/>(cached per membership, versioned)"]
    EP --> G["Guards: require_permission + record policies"]
    ENT["Tenant entitlements"] --> G
```

### 1.1 Permission code grammar
`<module>.<resource>.<action>`, for example `fees.invoice.approve` or `exams.marks.publish`.

- **Actions (closed set):** `view`, `create`, `update`, `delete`, `approve`, `reject`, `verify`, `publish`, `export`, `import`, `print`, `assign`, `configure`.
- **Page-level permissions** are derived from them. A nav item or page declares the permission it needs, usually `<module>.<resource>.view`.
- **Module-level** permission = any permission in the module (for nav grouping). There is also an explicit `<module>.*.configure` for module settings.
- **Field-level sensitivity** (for example viewing government IDs or medical notes) uses resource-qualified permissions such as `students.sensitive_profile.view`.

### 1.2 Scopes

| Scope type | Node table | Applies to |
|---|---|---|
| `institute` | institute | the whole tenant |
| `campus` | campus | the campus and everything in it |
| `org_unit` | org_unit (recursive) | the department and its sub-units, intersected with campus where relevant |
| `program` | program | the program and its sections |
| `section` | section | a class/batch in an academic year |
| `subject_offering` | subject_offering | a subject taught to a section in a term |
| `self` | — | records where the subject is the member themselves |
| `linked` | guardian_link | records of linked students (guardian) |

## 2. Authorization algorithm

```
authorize(ctx, permission, target):
  1. ENTITLEMENT: module(permission) ∈ tenant.entitlements and enabled (for target.campus) → else 403 MODULE_NOT_ENTITLED / MODULE_DISABLED
  2. TENANT STATE: if tenant.read_only and action ∉ {view, export, print} → 403 TENANT_READ_ONLY
     (payment of own subscription invoices is whitelisted)
  3. COLLECT grants G = {(effect, scope, source)} for `permission` from:
       - role assignments active now (valid_from ≤ now < valid_to), via role_permission
       - user overrides active now
     Wildcards: role_permission may hold "module.*.view" or "module.resource.*" (expanded at cache build).
  4. FILTER to grants whose scope COVERS target (target's scope path contains grant.scope node;
     self/linked evaluated by relationship).
  5. RESOLVE (first rule that matches wins):
       a. any user-override DENY covering target        → DENY
       b. any user-override ALLOW covering target       → ALLOW
       c. any role DENY covering target                 → DENY
       d. any role ALLOW covering target                → ALLOW
       e. default                                       → DENY
  6. RECORD POLICY (for queries): translate the allowed scopes into a queryset filter
     (e.g., campus_id IN (...) OR section_id IN (...)); module policies.py may add relationship
     rules (faculty → sections taught; guardian → linked students; student → self).
  7. SoD (R2): if action ∈ {approve, verify, publish} and target.created_by == ctx.user and the tenant enables
     "no self-approval" for that resource → DENY
```

**Why "deny wins, user override beats role":** administrators need to (a) carve exceptions out of broad roles ("this coordinator can do everything except delete attendance") and (b) grant one-off extra rights to one person without inventing a new role. Deny at a broader scope always beats allow at a narrower one *within the same tier* (user tier or role tier). A user-level ALLOW deliberately overrides a role-level DENY because it is an explicit, audited, usually time-boxed admin decision.

**Lock-out protection:** the tenant's last active Institute Admin assignment cannot be removed or demoted. Permissions marked `system_critical` (`iam.role.configure`, `iam.assignment.assign`) cannot be denied for the Institute Admin template-derived role.

**Caching:** the effective permission set per `membership_id` is computed once into a compact structure `{permission_code: [(effect, scope_type, scope_id)]}`. It is cached in Redis under `t:{tid}:perm:{mid}:{rbac_version}`. Any role, assignment or override change bumps the tenant's `rbac_version`, which invalidates the cache.

**Multiple roles:** a member can hold several assignments, for example Faculty @ section 10-A plus Coordinator @ campus North. Grants are unioned, then resolved as above. The UI "role selector" is a **view filter** (it focuses dashboards/navigation on one hat) and does not reduce the server-side permission set, unless the tenant enables "strict role switching" for auditing. In that case the session carries `active_assignment_ids` and only those count.

## 3. Default role templates

> **SUPERSEDED (2026-12-07) by DEC-007 / ADR-012.** The default templates are now the eleven `CLAUDE.md` institute roles (Institute Owner, Institute Admin, Director, Branch Admin, Academic Coordinator, Admission Officer, Accountant, Faculty, Examination Controller, Student, Parent/Guardian); Coordinator → Academic Coordinator, Finance Manager → Accountant; Inventory Manager moves to the optional pack. The permission matrix in §4 is retained as historical input and will be reissued for the new catalogue.

Super Admin is a **platform role**: it lives in the platform realm and has no tenant membership. The remaining nine are **tenant role templates**, cloned into each tenant at onboarding and fully editable afterwards.

| # | Role | Realm | Default scope type at assignment | Purpose |
|---|---|---|---|---|
| 1 | Super Admin | Platform | platform | Runs the SaaS |
| 2 | Institute Admin | Tenant | institute | Full tenant administration |
| 3 | Director | Tenant | institute or campus | Oversight, approvals, analytics |
| 4 | Coordinator | Tenant | campus / org_unit / program | Academic operations |
| 5 | Finance Manager | Tenant | institute or campus | Fees, payments, expenses |
| 6 | Examination Controller | Tenant | institute or campus | Exams and results |
| 7 | Inventory Manager | Tenant | campus | Inventory, assets, procurement receipts |
| 8 | Faculty | Tenant | section / subject_offering (auto-derived from teaching assignments) | Teaching |
| 9 | Student | Tenant | self | Learner |
| 10 | Guardian | Tenant | linked | Parent/guardian |

**Auto-derived assignments:** some scopes are derived from domain data instead of admin clicks. A faculty member's teaching assignments (`subject_offering.faculty`) and class-teacher designations automatically produce `section` / `subject_offering` scoped assignments of the tenant's configured "Teacher" role. Guardian links produce `linked` scopes. These are marked `source = derived` and are recomputed by event handlers.

### 3.1 Segment packs (additional templates offered at onboarding)
Campus Admin, Department Head / HOD, Admission Officer, Librarian, HR Manager, Accountant, Transport Manager, Hostel Warden, Placement Officer, Receptionist, Academic Auditor (read-only + export, time-boxed), Class Teacher.

## 4. Default permission matrix

Legend: **F** = full (all actions incl. configure); **M** = manage (view, create, update, delete, export, import, print, assign); **A** = approve/verify/publish in addition to view; **V** = view (+print); **E** = view + export; **O** = own records only (self/linked/taught scope); **–** = none. Composite cells such as "M+A" are additive.

Platform Super Admin is excluded: it has no tenant data access by default (support access grants are covered in `03` §7).

| Module / resource | Inst. Admin | Director | Coordinator | Finance Mgr | Exam Ctrl | Inventory Mgr | Faculty | Student | Guardian |
|---|---|---|---|---|---|---|---|---|---|
| Dashboard | F | E | V | V | V | V | O | O | O |
| Institute profile & branding | F | V | – | – | – | – | – | – | – |
| Campus mgmt | F | V | V | – | – | – | – | – | – |
| Departments / org units | F | V | V | – | – | – | V | – | – |
| Academic structure (years, programs, subjects, sections) | F | V | M | V | V | – | V | – | – |
| Admissions | F | A+E | M+A | V (fees) | – | – | – | O (own application) | O (ward application) |
| Student records | F | E | M | V (finance fields) | V | – | O (taught sections) | O (self) | O (linked) |
| Student sensitive profile (IDs, health) | F | V | V | – | – | – | – | O | O |
| Guardian records | F | V | M | V | – | – | O (taught) | O | O (self) |
| Faculty records | F | E | V | – | V | – | O (self) | – | – |
| Staff records | F | E | V | – | – | V | – | – | – |
| Timetable | F | V | M+A (publish) | – | V | – | O | O | O |
| Student attendance | F | E | M+A (condonation) | – | V (eligibility) | – | O: create/update within edit window | O | O |
| Faculty & staff attendance | F | E | V (dept) | – | – | – | O | – | – |
| Leave (staff) | F | A | A (dept) | – | – | – | O (apply) | – | – |
| Leave (student) | F | V | A | – | – | – | A (own sections, if configured) | O (apply) | O (apply for ward) |
| Fee structures & heads | F | V | – | F | – | – | – | – | – |
| Fee invoices & collections | F | E | V | M+A | – | – | – | O (view/pay) | O (view/pay) |
| Concessions / scholarships | F | A | create (request) | M (create) | – | – | – | – | – |
| Refunds | F | A | – | M | – | – | – | – | – |
| Exams (schedule, halls, hall tickets) | F | V | V | – | F | – | V | O | O |
| Marks entry | F | V | V | – | M+A (moderation) | – | O (create/update for own offerings) | – | – |
| Results publication | F | A | V | – | M+A (publish) | – | O (view own offerings) | O (published only) | O (published only) |
| LMS content | F | V | M | – | – | – | O (manage own courses) | O (consume) | O (view progress) |
| Assignments / quizzes | F | V | V | – | V | – | O (manage) | O (submit) | O (view) |
| Library | F | V | V | V (fines) | – | – | O (borrow) | O (borrow) | O (view) |
| Inventory & assets | F | E | V | V (valuation) | – | F | request | – | – |
| Procurement / expenses | F | A | request | M+A | – | M (requests, GRN) | request | – | – |
| Transport | F | V | V | V (fees) | – | – | V | O | O |
| Hostel | F | V | V | V (fees) | – | – | – | O | O |
| Communication / announcements | F | M+A | M (scoped audience) | M (fee reminders) | M (exam notices) | – | M (own sections) | O (receive/reply) | O (receive/reply) |
| Documents | F | V | M | M (finance) | M (exam) | M (inventory) | O | O | O |
| Certificates | F | A | M (request/issue) | – | M (transcripts) | – | – | O (request) | O (request) |
| Helpdesk | F | V | M (assigned) | M (assigned) | M (assigned) | M (assigned) | O (raise) | O (raise) | O (raise) |
| Events | F | A | M | – | – | – | V | V (register) | V |
| Placement | F | V | M | – | – | – | V | O | O |
| Alumni | F | V | M | – | – | – | – | – | – |
| Reports & BI | F | E (all) | E (scoped) | E (finance) | E (exams) | E (inventory) | O | O | O |
| Users & roles | F | V | – | – | – | – | – | – | – |
| Configuration (module settings) | F | – | configure (academic, attendance, timetable) | configure (fees) | configure (exams, results) | configure (inventory) | – | – | – |
| Audit logs | F | V | – | V (finance) | V (exams) | – | – | – | – |
| Subscription & billing | F | V | – | V | – | – | – | – | – |

### 4.1 Representative permission codes (excerpt of catalog)

| Code | Description | Typical sensitive? |
|---|---|---|
| `students.student.view` | View student directory/profile | |
| `students.student.create` | Create student (outside admission flow) | |
| `students.student.update` | Edit student profile | |
| `students.student.delete` | Soft-delete student (only if no academic/financial history) | yes |
| `students.sensitive_profile.view` | View government IDs, health information | yes |
| `students.transfer.approve` | Approve section/program/campus transfer | |
| `students.promotion.publish` | Run & publish promotion | yes |
| `attendance.record.create` | Mark attendance | |
| `attendance.record.update` | Edit attendance (within edit window; beyond window requires `attendance.record.override`) | |
| `attendance.condonation.approve` | Approve shortage condonation | |
| `fees.structure.configure` | Define fee structures | |
| `fees.invoice.create` | Generate invoices | |
| `fees.payment.create` | Record offline payment / issue receipt | yes |
| `fees.payment.reverse` | Reverse/cancel a receipt (creates a reversal document) | yes |
| `fees.concession.approve` | Approve concession | yes (SoD) |
| `fees.refund.approve` | Approve refund | yes (SoD) |
| `exams.marks.create` | Enter marks | |
| `exams.marks.verify` | Moderate/verify marks | |
| `results.result.publish` | Publish results | yes (SoD) |
| `iam.role.configure` | Create/edit roles | system_critical |
| `iam.assignment.assign` | Assign roles to members | system_critical |
| `reports.report.export` | Export reports | audited |
| `audit.log.view` | View audit log | |

## 5. Platform realm roles

> **SUPERSEDED (2026-12-07) by DEC-007 / ADR-012.** Platform roles are: SaaS Super Admin, Platform Operations Admin, Subscription Manager, Billing Administrator, Support Administrator, Platform Analyst (Platform Auditor optional).

| Role | Capabilities |
|---|---|
| Platform Super Admin | Everything in the platform console. MFA + IP allow-list required. Tenant data access only via a support access grant. |
| Platform Support | View tenants, health, usage. Request support access grants (approved by a Super Admin or auto-approved for read-only with a tenant opt-in policy). |
| Platform Billing | Plans, subscriptions, invoices, payments, dunning |
| Platform Auditor | Read-only of platform audit and security events |

Platform permissions use the `platform.<resource>.<action>` namespace and are evaluated by a separate guard. Tenant roles can never contain `platform.*` codes; this is enforced by a DB check constraint on the catalog's `realm` column.

## 6. Acceptance tests for RBAC (summary)
1. For every endpoint: unauthenticated → 401; authenticated without the permission → 403; with the permission at a non-covering scope → 403/404; with the covering scope → 2xx.
2. Deny override beats role allow; user allow beats role deny; expired overrides are ignored.
3. Multi-role union works; strict role switching limits to active assignments.
4. Derived faculty scopes appear and disappear with teaching assignment changes.
5. Last-admin lock-out protection holds.
6. The effective-permissions endpoint matches the server decisions, checked by property-based tests that compare UI-exposed permissions with guard outcomes.

## 7. Implementation notes (Phase 4)

- **Scope registry** (`platform_core/rbac/scopes.py`): core knows `institute` and `campus`. Modules register their own scope types: `department` registers `org_unit`; `academics` registers `program`, `section` and `subject_offering`. Core never imports a business module.
- **Coverage:** each record exposes a `ScopeTarget` (campus, org-unit path, program, section, offering). A grant covers a target if it is at the same node or an ancestor. An org-unit grant covers the whole subtree via materialised paths. A campus grant covers everything on that campus.
- **Lists use exactly the same rules as single records.** `Authorizer.query_filter()` compiles grants into `~UserDeny & (UserAllow | (RoleAllow & ~RoleDeny))`. A property test compares it with `allows()` over random grant sets.
- **Catalogue data** (programs, subjects, years, departments, calendar) can be read by anyone holding the view permission at any scope. Writes are checked at the record's scope.
- **Derived assignments:** teaching an offering gives the configured teacher role (`academics.teacher_role_code`, default `faculty`) at `subject_offering` scope. Class-teaching a section gives it at `section` scope. These are kept in sync automatically (`source = derived`).
- **Module enable hook:** enabling a module grants its default permissions to template-derived roles. Explicit grants and denies already on a role are never overwritten.
