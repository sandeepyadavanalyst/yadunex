# YADUNEX — Documentation Audit (Phase 1, Task A)

| Field | Value |
|---|---|
| Document | Documentation completeness audit |
| Version | 1.0 (for user review) |
| Date | 2026-12-07 |
| Status | **Draft: awaiting user review**. Nothing in this document is an approved decision. |
| Governing instructions | [`/CLAUDE.md`](../../CLAUDE.md) |
| Companion documents | [requirements-gap-analysis.md](requirements-gap-analysis.md), [architecture-approval-pack.md](../architecture/architecture-approval-pack.md), [open-decisions.md](../decisions/open-decisions.md) |

---

## 1. Scope and method

### 1.1 What was audited

| Source | Location | Notes |
|---|---|---|
| Project instructions | `CLAUDE.md` (supplied by the user in this session; now committed at repo root) | Treated as the **authoritative requirements baseline** for this audit |
| Existing architecture pack | `docs/00-REVIEW-SUMMARY.md` … `docs/14-deployment-architecture.md` (15 files, ~3,000 lines) | Written 2026-12-02 against an earlier "brief" that is **not in the repository** |
| ADRs | `docs/adr/ADR-000` … `ADR-010` (11 files) | All ten ADRs have status **Proposed** |
| READMEs | `README.md`, `backend/README.md`, `apps/mobile/README.md` | Describe running code |
| Repository structure | `sandeepyadavanalyst/yadunex` (branch `main`, commit `1034c62`) | Inspected read-only |
| Related repository | `sandeepyadavanalyst/yadunexgen` (commit `535dd73`) | Same `docs/` (byte-identical); diverged application code |

### 1.2 Method
1. Inventory of every Markdown document and its declared status.
2. Mapping of the 26 deliverables required by `CLAUDE.md` §9 to the existing documents.
3. Requirement-by-requirement comparison of `CLAUDE.md` §3–§10 with the existing documents (detail in [requirements-gap-analysis.md](requirements-gap-analysis.md)).
4. **Static, read-only inspection** of the repository to check whether documentation claims match what exists. No dependency was installed, no code was executed and no test was run. Statements about code below therefore describe **what the files contain**, not verified runtime behaviour.

### 1.3 Severity scale

| Severity | Meaning |
|---|---|
| **Critical** | Violates a mandatory `CLAUDE.md` principle or creates a tenant-isolation / legal risk. Must be resolved before any further implementation. |
| **High** | A required capability, document or rule is missing or contradicted. Must be resolved before the affected phase. |
| **Medium** | Incomplete or ambiguous; can be resolved during the module's specification. |
| **Low** | Editorial or consistency issue. |

---

## 2. Headline findings

| # | Finding | Severity |
|---|---|---|
| **AUD-001** | **Application code already exists without architecture approval.** The repository contains a Django/DRF backend (13 platform-core packages, 12 business modules, ~50 migrations including RLS migrations), three frontend apps (Next.js web, Next.js admin, Expo mobile), shared packages, CI workflows and an E2E harness. Git history shows "Phase 6: Operational ERP" merged on 2026-12-03. `CLAUDE.md` §2 forbids code until the user approves the architecture, and every ADR is still "Proposed". | **Critical** |
| **AUD-002** | **Documents contradict the repository state.** `docs/00-REVIEW-SUMMARY.md` states "No implementation code has been written yet". `README.md` says the current phase is Phase 5. `docs/12-development-roadmap.md` §2.2 says Phase 6 is "In review" while git shows it merged. All are dated 2026-12-02. | High |
| **AUD-003** | **The original requirements brief is missing.** Existing docs cite "brief §3", "brief §9", "brief §19", "brief §20" etc. The brief is not in the repository, so these references cannot be verified. `CLAUDE.md` is now the only requirements source in the repo. | High |
| **AUD-004** | **Two diverged repositories.** `yadunex` and `yadunexgen` share identical docs but different code (`yadunexgen` adds CBSE / Maharashtra Board Std 6–10 curriculum content, question banks and textbook data hard-coded in the web app). The canonical repository is undefined. | High |
| **AUD-005** | **Subscription data-deletion rule conflicts with `CLAUDE.md`.** `docs/06` §5 and `docs/08` §5 specify `cancelled → archived → crypto-shred/delete` automatically after a retention period. `CLAUDE.md` §6 states expiry must **never automatically delete** academic or financial records. | **Critical** |
| **AUD-006** | **Academic model lacks the structures `CLAUDE.md` names explicitly**: education boards, universities/affiliating bodies, streams (Science/Commerce), medium of instruction, Nursery/pre-primary, Junior College (Std 11–12), NEP-style degree semesters/credits and teaching mode (offline/online/hybrid). `docs/07` §2 has a generic program model but no board/university entity. | High |
| **AUD-007** | **Role catalogue differs from `CLAUDE.md`.** Docs define 4 platform roles and 9 tenant templates; `CLAUDE.md` requires 6 platform roles and 11 institute roles (Institute Owner, Branch Admin, Admission Officer and Accountant are missing as defaults; Inventory Manager is extra). | High |
| **AUD-008** | **No security threat model.** `CLAUDE.md` §9 item 20 requires one. Security content is spread across `docs/03` §7 and `docs/14` §9, with no threat enumeration, trust boundaries or residual-risk statement. | High |
| **AUD-009** | **Global identity tables have no row-level protection.** `identity_user`, `identity_auth_session` etc. are readable by the runtime DB role for all users (inspected migrations: RLS is applied to tenant tables only). A SQL-injection or ORM-misuse bug could enumerate every user on the platform. Not discussed in the docs. | High |
| **AUD-010** | **Platform-staff access to tenant data is designed but not built.** `docs/03` §7 and FR-PLT-002 require time-boxed, reason-coded support access grants. No such model exists in the code (grep found no support-grant model), and `docs/12` lists it as an open item. | High |

---

## 3. Deliverable completeness (CLAUDE.md §9)

Legend: ✅ Complete enough for approval review · 🟡 Partial · ❌ Missing. "New" = produced in this Phase 1 pass.

| # | Required deliverable | Existing coverage | Rating | Action in this pass |
|---|---|---|---|---|
| 1 | Project overview | `README.md`, `docs/01-PRD.md` §1–§2 | 🟡 PRD written for a generic global ERP, not for the Maharashtra/CBSE scope in `CLAUDE.md` | Overview restated in the approval pack §1–§3 |
| 2 | Complete SRS | `docs/02-SRS.md` | 🟡 Platform core detailed; 34 ERP modules only one line each; no board/university/stream requirements | Gaps listed in gap analysis; SRS revision is a post-approval task |
| 3 | Functional requirements catalogue | `docs/02-SRS.md` §2–§3 | 🟡 IDs exist for platform core only (FR-PLT/TEN/IAM/RBAC/SUB/MOD/CFG/AUD) | Gap analysis §3 |
| 4 | Non-functional requirements catalogue | `docs/02-SRS.md` §4 | 🟡 Good numeric targets; security and privacy NFRs not itemised with IDs; no India-specific compliance | Gap analysis §3.8 |
| 5 | User personas and use cases | `docs/01-PRD.md` §4 (personas only) | 🟡 No use cases; personas do not match `CLAUDE.md` role list | Persona mapping in approval pack §9.4 |
| 6 | System context diagram | `docs/03` §2 (mixed context + container) | 🟡 | **New:** [system-context.md](../architecture/system-context.md) |
| 7 | Container and component architecture | `docs/03` §2, §6 | 🟡 | **New:** [component-architecture.md](../architecture/component-architecture.md) |
| 8 | Multi-tenant architecture design | `docs/03`, ADR-002 | ✅ Strong; alternatives only briefly evaluated | Re-evaluated in approval pack §6 |
| 9 | Tenant lifecycle & provisioning spec | `docs/06` §5 (subscription states only) | 🟡 No registration → approval → provisioning spec; conflicts with "no auto-delete" | Approval pack §11 |
| 10 | AuthN & AuthZ specification | `docs/03` §7, `docs/05`, `docs/09` §3 | 🟡 Spread over three docs; inconsistent cookie/CSRF details (AUD-021) | Approval pack §10, [tenant-request-lifecycle.md](../architecture/tenant-request-lifecycle.md) |
| 11 | Complete database entity catalogue | `docs/07`, `docs/08` | 🟡 R1 entities only; extended modules summarised | **New:** [erd-design-plan.md](../data/erd-design-plan.md) §3 |
| 12 | ERD diagrams by domain | `docs/07` §1–§6 | 🟡 Missing academic-reference (board/university), teaching mode, assignments, learning resources | erd-design-plan.md §4 |
| 13 | Database schema design | `docs/07`, `docs/08` | 🟡 | Post-approval |
| 14 | Data dictionary | `docs/08` | 🟡 Platform + R1 only; `docs/data-dictionary.yaml` promised but absent | Post-approval |
| 15 | PostgreSQL RLS policy design | `docs/03` §5.2, `backend/README.md` | 🟡 Tenant tables only; no design for identity, platform, audit, or reporting roles | Approval pack §7 |
| 16 | Module-wise functional specifications | Template only (`ADR-000`) | ❌ None written, although six phases of modules were implemented | Post-approval, one per module |
| 17 | API architecture & endpoint catalogue | `docs/09` | 🟡 Abridged catalogue (16 endpoints) | Approval pack §15 |
| 18 | OpenAPI specification plan | `docs/09` §1, §10 (principles) | 🟡 No published spec; generation and governance described | Approval pack §15.4 |
| 19 | UI/UX and portal architecture | `docs/10`, `docs/11` | ✅ Design system and wireframes; portal split described | Not re-reviewed in depth |
| 20 | Security threat model | — | ❌ | **New:** [tenant-threat-model.md](../security/tenant-threat-model.md) |
| 21 | Testing strategy | `docs/13` | ✅ Strong isolation-test design | Referenced |
| 22 | Deployment architecture | `docs/14` | ✅ Cloud-agnostic; region/provider open | Approval pack §17 |
| 23 | Backup & DR plan | `docs/14` §7 | 🟡 Targets set; no runbooks, no tenant-restore procedure detail, conflicting RPO (5–15 min vs ≤15 min) | Approval pack §17.3 |
| 24 | Development roadmap | `docs/12` | 🟡 Reflects code-first execution; needs re-baselining | Approval pack §21 |
| 25 | Architecture Decision Records | `docs/adr/` (10 ADRs, all Proposed) | 🟡 No ADRs for academic model, subscription retention, payments, region | [open-decisions.md](../decisions/open-decisions.md) |
| 26 | MVP scope & acceptance criteria | `docs/12` §2.1 (one paragraph) | 🟡 | **New:** [mvp-scope.md](../project/mvp-scope.md) |

**Summary:** 4 of 26 deliverables are complete enough for review, 19 are partial and 3 are missing (module specs, threat model, explicit use cases). This pass adds the threat model, context and component architecture, ERD plan, MVP scope and decision log, and consolidates the rest into the approval pack.

---

## 4. Detailed findings

### 4.1 Missing documents

| ID | Missing item | Why it matters | Severity |
|---|---|---|---|
| AUD-011 | Original requirements brief | Existing docs reference brief sections that cannot be checked | High |
| AUD-012 | Module specifications (one per module) | Admissions, students, attendance, timetable, LMS, comms, documents, leave and HR modules were coded with no written spec; acceptance criteria cannot be traced | High |
| AUD-013 | Security threat model | Required deliverable; isolation controls need a threat basis | High (addressed by new doc) |
| AUD-014 | Use-case catalogue | Personas exist without use cases; MVP acceptance is hard to test | Medium |
| AUD-015 | Tenant lifecycle & provisioning specification | Registration, approval, provisioning, owner hand-over, offboarding not specified end-to-end | High |
| AUD-016 | Privacy / DPDP compliance note | `CLAUDE.md` scope (Maharashtra, CBSE) implies India; minors' data and parental consent obligations are not analysed | High |
| AUD-017 | Payment architecture & reconciliation spec | Fees are core to `CLAUDE.md`; gateway, settlement, reconciliation and money-flow model are undecided (D2) | High |
| AUD-018 | Operational runbooks (incident, restore, key rotation, tenant export) | Referenced in `docs/14` §8 but not present | Medium |
| AUD-019 | `docs/data-dictionary.yaml` | Promised machine-readable dictionary used by a CI linter; absent | Medium |
| AUD-020 | Module Spec / ADR for curriculum content (`yadunexgen`) | Board textbook and question-bank content raises licensing and tenant-configurability questions | Medium |

### 4.2 Incomplete specifications

| ID | Area | Gap | Severity |
|---|---|---|---|
| AUD-021 | Web session security | `docs/09` §3.1: access cookie `SameSite=Lax` + `yx_csrf` token. `README.md`: `SameSite=Strict` + `Origin` check + `X-YX-Requested` header. Two different CSRF designs. | Medium |
| AUD-022 | Config override modes | `docs/07` ERD lists `inherit\|override_allowed\|locked`; `docs/03` §3.2 says `inherit` was dropped | Low |
| AUD-023 | Permission action set | `docs/05` §1.1 closed set excludes `override`, `reverse`; `docs/08` regex includes them | Low |
| AUD-024 | RLS role model | `docs/03` §5.2 defines a `yadunex_platform` role with `BYPASSRLS`; `infra/postgres/init.sql` creates only `yadunex_owner` (LOGIN, CREATEDB) and `yadunex_app`. The platform aggregate path is undocumented as built. | Medium |
| AUD-025 | Membership revocation latency | Membership cached up to 60 s; impact on a dismissed staff member not analysed | Medium |
| AUD-026 | Fees, exams, results | Designed in `docs/07` but no module code exists; specs remain at ERD level | High (these are MVP-critical) |
| AUD-027 | Teaching delivery modes | Only "live-class links" in LMS; no model for online/hybrid sessions, online attendance, or mode per section | High |
| AUD-028 | Backup / DR | RPO stated as "≤ 15 min" (SRS) and "≤ 5–15 min" (deployment); single-tenant restore described but not specified | Medium |
| AUD-029 | Reporting | Report catalogue, report-level permissions and PII masking in exports not specified beyond principles | Medium |
| AUD-030 | Data export for tenants | FR-TEN-009 mentions machine-readable export; format, contents and timing undefined | Medium |

### 4.3 Conflicting requirements

| ID | Conflict | Sources | Severity |
|---|---|---|---|
| AUD-001 | Code exists vs "no code before approval" | `CLAUDE.md` §2 vs repo | Critical |
| AUD-005 | Auto-delete after cancellation vs "never automatically delete" | `docs/06` §5, `docs/08` §5 vs `CLAUDE.md` §6 | Critical |
| AUD-007 | Role catalogue | `docs/05` §3, §5 vs `CLAUDE.md` §5 | High |
| AUD-031 | Terminology: "Campus" everywhere in docs/code vs "Branches and campuses" in `CLAUDE.md` | `docs/*` vs `CLAUDE.md` §3 | Medium |
| AUD-032 | Scope: 34 modules (library, hostel, transport, inventory, procurement, placement, alumni, helpdesk, events…) vs the 17 capability areas in `CLAUDE.md` §3 | `docs/01` §7 vs `CLAUDE.md` | High (scope risk) |
| AUD-033 | Market: docs treat market as open (D1) and design for global jurisdictions; `CLAUDE.md` names Maharashtra State Board and CBSE, implying India first | `docs/00` §3 vs `CLAUDE.md` §3 | Medium |
| AUD-034 | Expired tenants: "login limited to Institute Admin" (`docs/06` §3) vs `CLAUDE.md` Institute Owner role, who should retain export access | `docs/06` vs `CLAUDE.md` §5 | Medium |
| AUD-035 | Organization above tenant (`docs/03` §3) vs `CLAUDE.md` model where the institute (tenant) owns its branches | `docs/03` vs `CLAUDE.md` §3 | Low (organization can be deferred) |

### 4.4 Ambiguous business rules

| ID | Ambiguity | Question to resolve |
|---|---|---|
| AUD-036 | Who may register a tenant | Self-service public sign-up with platform approval, or sales-led only? |
| AUD-037 | Institute Owner vs Institute Admin | Is the Owner the contractual/billing owner who cannot be removed by an Admin? How is ownership transferred? |
| AUD-038 | Student identity across academic years | Docs separate `student` and `enrollment` (good); rule for re-admission, year repeat, and board change (e.g. SSC → Junior College in the same tenant) unspecified |
| AUD-039 | Student moving between tenants | Transfer certificate (TC/LC) issuance is in scope; is any data carried to a new tenant? (Recommended: no, only via documents the guardian carries) |
| AUD-040 | Fee collection money flow | Does the platform collect fees on behalf of institutes (aggregator model, regulated) or does each institute use its own merchant account? |
| AUD-041 | Guardian login | One guardian account across siblings in different tenants? (Identity model supports it; UX/consent rules undefined) |
| AUD-042 | Minimum age for student login | Young children (Nursery–Std 4) probably should not have logins; rule undefined |
| AUD-043 | Grace period and suspension | Durations are placeholders (7 + 15 days); who can extend; what "read-only" includes (fee collection from parents during suspension?) |
| AUD-044 | Downgrade over limits | "Over-limit mode" blocks new records; does that block admissions mid-cycle? |
| AUD-045 | Academic-year rollover | Promotion rules for board exams (Std 10, Std 12) and university results not defined |

### 4.5 Missing security requirements

| ID | Missing requirement | Severity |
|---|---|---|
| AUD-046 | Threat model with trust boundaries (now drafted) | High |
| AUD-047 | Protection of global identity tables from cross-tenant enumeration (AUD-009) | High |
| AUD-048 | Children's data: verifiable guardian consent, no behavioural tracking or targeted advertising (DPDP Act 2023 §9 obligations, subject to legal review) | High |
| AUD-049 | Data residency (India region) commitment | Medium |
| AUD-050 | Password reset and account-recovery threat analysis (reset flow exists in code, migration `0003_password_reset_and_preferences`) | Medium |
| AUD-051 | Export/report PII masking rules and approval for bulk exports | Medium |
| AUD-052 | Secrets management in local/dev (`init.sql` contains development passwords: acceptable for dev only; production rule must be explicit) | Low |
| AUD-053 | Supply-chain controls for three JS apps + Python (lockfiles exist; SBOM/signing described in `docs/14` but no CI step yet) | Medium |
| AUD-054 | Webhook security for payment callbacks (designed; not built) | High (when fees start) |
| AUD-055 | Malware scanning of uploads (listed as open item in `docs/12`) | Medium |
| AUD-056 | Security logging: what must never be logged (tokens, OTPs, Aadhaar, health notes) — principle stated, no list | Medium |

### 4.6 Missing database relationships

| ID | Missing relationship / entity | Severity |
|---|---|---|
| AUD-057 | `education_board` / `university` (affiliating body) ↔ tenant affiliation ↔ program | High |
| AUD-058 | `stream` (Science/Commerce/Arts) ↔ program / program level ↔ subject combinations | High |
| AUD-059 | `medium_of_instruction` ↔ section / program | Medium |
| AUD-060 | `teaching_mode` and online session ↔ section / subject offering / attendance session | High |
| AUD-061 | `enrollment` ↔ board registration / university enrolment numbers (e.g. board seat number, university PRN) | Medium |
| AUD-062 | `assignment` ↔ `subject_offering` and `learning_resource` ↔ `subject_offering` (only summarised in `docs/07` §7) | Medium |
| AUD-063 | `fee_structure` ↔ stream / quota / category (reserved-category concessions common in Maharashtra) | Medium |
| AUD-064 | `institute_owner` ↔ subscription contact / billing account | Medium |
| AUD-065 | `support_access_grant` ↔ audit entries ↔ tenant notification | High |
| AUD-066 | `tenant_registration_request` (pre-tenant entity) ↔ approval ↔ provisioned tenant | High |

### 4.7 Missing tenant-isolation controls

| ID | Control | Status in docs | Status in repo (static inspection) | Severity |
|---|---|---|---|---|
| AUD-067 | RLS on identity / session tables (self-row policy) | Not designed | Absent | High |
| AUD-068 | Separate DB role for platform aggregates (no BYPASSRLS in request path) | Designed (`yadunex_platform`) | Role not created; platform jobs iterate tenants under `tenant_context` (safer than BYPASSRLS) | Medium (doc to be reconciled) |
| AUD-069 | Tenant-scoped object-storage keys and presigned URLs | Designed | Files service present; S3 backend listed as open item | Medium |
| AUD-070 | Tenant-scoped search indexes | Designed | Postgres search module present; not reviewed | Low |
| AUD-071 | Per-tenant encryption keys (crypto-shredding) | Designed | Not observed | Medium |
| AUD-072 | Support access grant with tenant visibility | Designed | Absent | High |
| AUD-073 | Isolation meta-test coverage of every endpoint | Designed | `tests/isolation/` present (not executed in this audit) | — (verify in conformance review) |
| AUD-074 | Cache key namespacing per tenant | Designed | Not reviewed | Low |
| AUD-075 | Report / export isolation (tenant prefix, audited download) | Designed | Reports module not built | Medium |

---

## 5. Document quality observations

| ID | Observation | Recommendation |
|---|---|---|
| AUD-076 | All ADRs are "Proposed" though implemented | After approval, mark each ADR Accepted / Superseded explicitly, with approver and date |
| AUD-077 | Docs mix design and implementation status (e.g. "Implementation notes (Phase 3)") | Keep status in the roadmap only; design docs describe the approved target |
| AUD-078 | No document owner, approver or change log fields | Add a header block (owner, approver, version, change log) to every controlled document |
| AUD-079 | Numbering scheme `00–14` conflicts with `CLAUDE.md` §9 numbering (1–26) | Keep existing filenames; maintain the mapping table in §3 of this audit |
| AUD-080 | Strong material worth keeping | The isolation strategy (`docs/03` §5), RBAC algorithm (`docs/05` §2), entitlement model (`docs/06`), testing strategy (`docs/13`) and API conventions (`docs/09`) are high quality and are reused by this pack |

---

## 6. Recommendations

1. **Freeze feature development** on both repositories until the architecture approval pack is approved (DEC-001 in [open-decisions.md](../decisions/open-decisions.md)).
2. **Decide the status of existing code** (ratify as baseline, keep as reference, or rebuild) and the **canonical repository** (DEC-001, DEC-002).
3. Resolve the two **Critical** conflicts: unapproved code (AUD-001) and automatic deletion (AUD-005).
4. Approve the **academic reference model** (boards, universities, streams, mediums, teaching modes) before any further academic or fee work (DEC-015).
5. Adopt the `CLAUDE.md` **role catalogue** as default templates (DEC-007).
6. After approval, run a **conformance review** of the existing code against the approved architecture, producing a remediation backlog, before new features.
7. Write **module specifications** for already-built modules retroactively, then for MVP modules not yet built (fees, exams/results, assignments).

---

## 7. Change log

| Version | Date | Change |
|---|---|---|
| 1.0 | 2026-12-07 | First audit against `CLAUDE.md` |
