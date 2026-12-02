"""The 34-module product catalog (docs/01-PRD.md §7) with HARD dependencies from
docs/04-module-dependency-matrix.md §2.

Entries here are placeholders (`implemented=False`) until each module ships; its real manifest
then replaces the placeholder. Placeholders let the platform sell, enable and dependency-check
modules from day one.
"""

from yadunex.platform_core.common.modules import HARD, ModuleManifest


def _m(code, name, tier, *hard_deps):
    return ModuleManifest(code=code, name=name, tier=tier, depends_on={d: HARD for d in hard_deps}, implemented=False)


CATALOG = [
    _m("dashboard", "Dashboard & Analytics", "core"),
    _m("department", "Department Management", "core"),
    _m("academics", "Academic Management", "core", "department"),
    _m("admissions", "Admission & Enrollment", "core", "academics", "students"),
    _m("students", "Student Information", "core", "academics"),
    _m("faculty", "Faculty Management", "core", "department", "academics"),
    _m("staff", "Staff Management", "standard", "department"),
    _m("timetable", "Timetable & Scheduling", "standard", "academics", "students", "faculty"),
    _m("attendance", "Student Attendance", "core", "academics", "students", "faculty"),
    _m("hr_attendance", "Faculty & Staff Attendance", "standard", "department"),
    _m("leave", "Leave Management", "standard"),
    _m("fees", "Fee & Financial Management", "core", "academics", "students"),
    _m("exams", "Examination Management", "standard", "academics", "students", "faculty"),
    _m("results", "Result & Grade Management", "standard", "academics", "students", "exams"),
    _m("lms", "Learning Management System", "professional", "academics", "students", "faculty"),
    _m("assessments", "Assignments & Assessments", "standard", "academics", "students", "faculty"),
    _m("library", "Library Management", "professional", "students"),
    _m("inventory", "Inventory & Assets", "professional", "department"),
    _m("transport", "Transport Management", "professional", "students"),
    _m("hostel", "Hostel Management", "professional", "students"),
    _m("comms", "Communication & Notifications", "core"),
    _m("documents", "Document Management", "core"),
    _m("certificates", "Certificate Management", "standard", "academics", "students"),
    _m("helpdesk", "Helpdesk & Complaints", "professional"),
    _m("events", "Event Management", "professional"),
    _m("placement", "Placement Management", "enterprise", "academics", "students", "results"),
    _m("alumni", "Alumni Management", "enterprise", "students"),
    _m("procurement", "Expense & Procurement", "professional", "department"),
    _m("reports", "Reports & Business Intelligence", "core"),
    ModuleManifest(code="billing", name="Subscription & Billing", tier="platform", toggleable=False, implemented=False),
]
