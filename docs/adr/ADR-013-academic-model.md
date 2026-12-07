# ADR-013: Configurable academic model with reference catalogue and per-year enrolment

- Status: **Accepted** (2026-12-07, DEC-015, approved by the user)
- Date: 2026-12-07
- Extends: `docs/07-database-erd.md` §2–§4
- Detail: `docs/data/erd-design-plan.md` §4 (D5–D7), §5.3–§5.5; approval pack §12

## Context
`CLAUDE.md` §3 and §7 require school (Nursery–Std 10), Maharashtra State Board and CBSE, Junior College Science and Commerce, degree programs (B.Com, B.Sc, B.A., BBA, BCA), coaching, multiple boards and universities, multiple academic years and offline/online/hybrid teaching, with no hard-coded hierarchy and preserved history.

## Decision
1. **Platform reference catalogue** (global, no tenant data): `education_board`, `university`, `curriculum_template` (versioned data; board/university specifics validated by a named academic domain expert).
2. **Tenant configuration** (RLS): `tenant_affiliation` (tenant or branch → board/university), `program` (category: pre-primary, school, junior college, degree, coaching, …), `stream`, `program_level`, `subject`, `curriculum_version`, `subject_group` (elective rules), `medium_of_instruction`, `academic_year`, `term`, `section` (branch × year × level × stream × medium × **delivery mode**), `subject_offering`, `teaching_assignment`.
3. Tenants **copy** templates into their own configuration; later template changes never alter a tenant's data silently.
4. **Student vs enrolment:** the student record is permanent; each academic year creates one enrolment linked to a section. Attendance records, fee assignments, marks, results and assignment submissions reference the **enrolment**.
5. **Delivery mode** (offline/online/hybrid) on section, overridable on subject offering and class session; online presence recorded per attendance record. MVP stores meeting links only.
6. History is immutable: promotion closes one enrolment and opens the next; past enrolments, results and invoices are never rewritten.

## Consequences
+ All `CLAUDE.md` program types configurable without code; boards can differ per branch.
+ Correct history after section transfers and promotions.
− Existing academics, students and attendance code (built on student-level links) needs remediation; quantified in the conformance review (DEC-001).
− Board/university templates depend on domain-expert validation; textbook/question content stays excluded pending DEC-028.
