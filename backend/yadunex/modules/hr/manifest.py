from yadunex.platform_core.common.modules import HARD, SOFT, ModuleManifest, NavItem, Perm, Setting

EMPLOYEES = (
    "director",
    "coordinator",
    "campus_admin",
    "finance_manager",
    "exam_controller",
    "inventory_manager",
    "faculty",
)
APPROVERS = ("director", "campus_admin")

LEAVE = ModuleManifest(
    code="leave",
    name="Leave Management",
    tier="standard",
    depends_on={"academics": SOFT, "documents": SOFT},
    permissions=(
        Perm("leave.request.create", "Apply for leave", default_roles=EMPLOYEES),
        Perm("leave.request.view", "View colleagues' leave", default_roles=(*APPROVERS, "coordinator")),
        Perm("leave.request.approve", "Approve or reject leave", sensitive=True, default_roles=APPROVERS),
        Perm("leave.type.configure", "Configure leave types and quotas"),
    ),
    settings=(
        Setting(
            "leave.weekly_off",
            {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": 6}, "uniqueItems": True},
            [6],
            description="Weekly off days not counted as leave (0 = Monday … 6 = Sunday)",
        ),
        Setting(
            "leave.year_start_month",
            {"type": "integer", "minimum": 1, "maximum": 12},
            1,
            scopes=("institute",),
            description="Month in which leave quotas reset",
        ),
    ),
    nav=(NavItem("leave", "Leave", "/leave", "leave.request.create", "calendar-off", group="People"),),
)

HR_ATTENDANCE = ModuleManifest(
    code="hr_attendance",
    name="Faculty & Staff Attendance",
    tier="standard",
    depends_on={"department": HARD, "leave": SOFT},
    permissions=(
        Perm("hr_attendance.checkin.create", "Check in and out", default_roles=EMPLOYEES),
        Perm("hr_attendance.record.view", "View staff attendance", default_roles=(*APPROVERS, "coordinator")),
        Perm(
            "hr_attendance.record.update",
            "Mark and correct staff attendance",
            sensitive=True,
            default_roles=("campus_admin",),
        ),
    ),
    nav=(
        NavItem(
            "hr_attendance",
            "Staff attendance",
            "/hr/attendance",
            "hr_attendance.checkin.create",
            "user-check",
            group="People",
        ),
    ),
)

MANIFESTS = [LEAVE, HR_ATTENDANCE]
