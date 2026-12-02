# YADUNEX — Module Dependency Matrix (Deliverable #7)

## 1. Dependency types

| Type | Symbol | Meaning | Enforcement |
|---|---|---|---|
| Hard | **H** | The module cannot function without the dependency. Enabling it requires the dependency to be enabled; disabling the dependency is blocked while the dependent is enabled. | Module manager + import-linter contract |
| Soft | **s** | The module integrates when the dependency is present, for example "library fines post to fees if fees is enabled, otherwise they are tracked locally". | Feature check at runtime (`modules.is_enabled("fees")`) |
| Event | **e** | Consumes events only, with no import coupling. | Event subscription |

**Always-on platform core** (not toggleable, so not shown as columns): `tenancy`, `identity`, `iam` (User & Access, #32), `rbac`, `entitlements`, `config`, `audit` (#33), `numbering`, `workflow`, `files`, `notify`-core, `billing` (#34), `institute` (#2), `campus` (#3). Every module hard-depends on these.

## 2. Matrix (row depends on column)

Columns: DEP=department, ACA=academics, ADM=admissions, STU=students, FAC=faculty, STF=staff, TT=timetable, ATT=attendance, HRA=hr_attendance, LV=leave, FEE=fees, EXM=exams, RES=results, LMS=lms, ASM=assessments, COM=comms, DOC=documents.

| Module ↓ / depends on → | DEP | ACA | ADM | STU | FAC | STF | TT | ATT | HRA | LV | FEE | EXM | RES | LMS | ASM | COM | DOC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 dashboard | s | s | s | s | s | s | s | s | s | s | s | s | s | s | s | s | s |
| 4 department | – | | | | | | | | | | | | | | | | |
| 5 academics | **H** | – | | | | | | | | | | | | | | | |
| 6 admissions | | **H** | – | **H** | | | | | | | s | | | | | s | **H** |
| 7 students | | **H** | | – | | | | | | | | | | | | s | **H** |
| 8 faculty | **H** | **H** | | | – | | | | | | | | | | | s | **H** |
| 9 staff | **H** | | | | | – | | | | | | | | | | s | **H** |
| 10 timetable | | **H** | | **H** | **H** | | – | | | e | | | | | | s | |
| 11 attendance | | **H** | | **H** | **H** | | s | – | | e | | | | | | s | |
| 12 hr_attendance | **H** | | | | s | s | s | | – | e | | | | | | s | |
| 13 leave | | | | s | s | s | | e | e | – | | | | | | s | s |
| 14 fees | | **H** | s | **H** | | | | | | | – | | | | | s | **H** |
| 15 exams | | **H** | | **H** | **H** | | s | s | | | s | – | | | | s | |
| 16 results | | **H** | | **H** | | | | s | | | | **H** | – | | s | s | **H** |
| 17 lms | | **H** | | **H** | **H** | | | | | | | | | – | s | s | **H** |
| 18 assessments | | **H** | | **H** | **H** | | | | | | | | s | s | – | s | **H** |
| 19 library | | | | **H** | s | s | | | | | s | | | | | s | |
| 20 inventory | **H** | | | | | s | | | | | | | | | | s | **H** |
| 21 transport | | | | **H** | | s | | | | | s | | | | | s | |
| 22 hostel | | | | **H** | | s | | | | | s | | | | | s | |
| 23 comms | | | | | | | | | | | | | | | | – | s |
| 24 documents | | | | | | | | | | | | | | | | | – |
| 25 certificates | | **H** | | **H** | | | | | | | s | | s | | | s | **H** |
| 26 helpdesk | s | | | s | s | s | | | | | | | | | | s | s |
| 27 events | | | | s | s | s | | | | | s | | | | | s | s |
| 28 placement | | **H** | | **H** | | | | | | | | | **H** | | | s | **H** |
| 29 alumni | | | | **H** | | | | | | | s | | | | | s | |
| 30 procurement | **H** | | | | | s | | | | | | | | | | s | **H** |
| 31 reports | s | s | s | s | s | s | s | s | s | s | s | s | s | s | s | s | s |

**Note on comms (#23):** notification delivery is a platform-core service (`notify`). The toggleable `comms` module adds announcements, circulars, messaging, audience builder and templates UI. So "s" on COM means "rich communication features if enabled". Transactional notifications (OTP, fee receipt) always work through core `notify`.

**Note on documents (#24):** file storage (`files`) is core. The `documents` module adds the document-management UI, folders, retention labels and versioning UI. "H" on DOC is therefore satisfied by core `files` for attachments. The module toggle governs the DMS UI.

## 3. Dependency graph (hard dependencies only)

```mermaid
flowchart LR
    CORE["Platform core<br/>(institute, campus, iam, rbac, config, audit, files, notify, billing)"]
    DEP[department] --> CORE
    ACA[academics] --> DEP
    STU[students] --> ACA
    FAC[faculty] --> ACA & DEP
    STF[staff] --> DEP
    ADM[admissions] --> STU & ACA
    TT[timetable] --> ACA & STU & FAC
    ATT[attendance] --> ACA & STU & FAC
    HRA[hr_attendance] --> DEP
    FEE[fees] --> STU & ACA
    EXM[exams] --> ACA & STU & FAC
    RES[results] --> EXM
    LMS[lms] --> ACA & STU & FAC
    ASM[assessments] --> ACA & STU & FAC
    LIB[library] --> STU
    INV[inventory] --> DEP
    TRN[transport] --> STU
    HOS[hostel] --> STU
    CERT[certificates] --> STU & ACA
    PLC[placement] --> STU & RES
    ALU[alumni] --> STU
    PRC[procurement] --> DEP
    LV[leave] --> CORE
    COM[comms] --> CORE
    DOCS[documents] --> CORE
    HD[helpdesk] --> CORE
    EVT[events] --> CORE
```

## 4. Lifecycle rules

| Operation | Rule |
|---|---|
| Enable module M | Requires: M entitled by subscription; all **H** deps enabled (the UI offers "enable with dependencies"); runs `M.on_tenant_enable()` (idempotent seed of defaults, roles get no new permissions automatically except Institute Admin). |
| Disable module M | Blocked if any enabled module has **H** on M (it lists the dependents). Otherwise: status → `disabled`, data retained, APIs return `403 MODULE_DISABLED`, scheduled jobs for M paused, navigation hidden. Historic records still appear in **reports marked "archived module"** if the tenant has `reports.archived.view`. |
| Entitlement lost (downgrade) | The module goes to `entitlement_suspended`: read-only for N days (configurable, default 90) then hidden. It is never deleted. Re-entitlement restores it instantly. |
| Data deletion | Only through the tenant offboarding/retention engine, never through a module toggle. |
| Campus-level enablement | A module may be enabled for a subset of campuses (`tenant_module_campus`). **H** deps must also be enabled for those campuses. |

## 5. Module manifest contract (example)

```python
# modules/attendance/manifest.py
MANIFEST = ModuleManifest(
    code="attendance",
    name="Student Attendance",
    version="1.0.0",
    tier="core",
    depends_on={"academics": HARD, "students": HARD, "faculty": HARD,
                "timetable": SOFT, "comms": SOFT},
    consumes_events=["leave.LeaveApproved"],
    publishes_events=["attendance.AttendanceMarked", "attendance.ThresholdBreached"],
    features=[
        Feature("attendance.period_wise", "Period-wise attendance"),
        Feature("attendance.qr_marking", "QR self check-in"),
        Feature("attendance.offline_mobile", "Offline marking on mobile"),
    ],
    permissions=[
        Perm("attendance.record.view"), Perm("attendance.record.create"),
        Perm("attendance.record.update"), Perm("attendance.record.export"),
        Perm("attendance.condonation.approve"), Perm("attendance.settings.configure"),
    ],
    settings=[
        Setting("attendance.mode", schema={"enum": ["daily", "period", "session"]},
                default="daily", scopes=["institute", "campus"]),
        Setting("attendance.min_percentage", schema={"type": "number", "minimum": 0, "maximum": 100},
                default=75, scopes=["institute", "campus"]),
        Setting("attendance.edit_window_hours", schema={"type": "integer"}, default=48,
                scopes=["institute", "campus"]),
    ],
    nav=[NavItem("Attendance", "/attendance", permission="attendance.record.view")],
)
```
