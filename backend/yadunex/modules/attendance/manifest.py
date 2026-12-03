from yadunex.platform_core.common.modules import HARD, SOFT, ModuleManifest, NavItem, Perm, Setting

MARKERS = ("faculty", "coordinator", "campus_admin")
VIEWERS = ("director", "coordinator", "campus_admin", "faculty", "student", "guardian")

MANIFEST = ModuleManifest(
    code="attendance",
    name="Student Attendance",
    tier="core",
    depends_on={"academics": HARD, "students": HARD, "faculty": HARD, "timetable": SOFT, "comms": SOFT},
    permissions=(
        Perm("attendance.record.view", "View attendance", default_roles=VIEWERS),
        Perm("attendance.record.create", "Take attendance", default_roles=MARKERS),
        Perm(
            "attendance.record.update",
            "Correct attendance after the edit window",
            sensitive=True,
            default_roles=("coordinator", "campus_admin"),
        ),
        Perm("attendance.record.export", "Export attendance registers", default_roles=("coordinator", "campus_admin")),
    ),
    settings=(
        Setting(
            "attendance.mode",
            {"type": "string", "enum": ["daily", "period"]},
            "daily",
            description="Daily (once per section) or period-wise (per subject lesson)",
        ),
        Setting(
            "attendance.edit_window_days",
            {"type": "integer", "minimum": 0, "maximum": 30},
            2,
            description="Days after which only correctors may change a register",
        ),
        Setting(
            "attendance.threshold_percent",
            {"type": "integer", "minimum": 1, "maximum": 100},
            75,
            description="Guardians and the class teacher are alerted when a student falls below this",
        ),
        Setting(
            "attendance.alert_min_sessions",
            {"type": "integer", "minimum": 1, "maximum": 200},
            10,
            description="No alerts until a student has at least this many recorded sessions this year",
        ),
        Setting(
            "attendance.alert_channels",
            {"type": "array", "items": {"type": "string", "enum": ["email", "sms", "push"]}, "uniqueItems": True},
            ["email", "push"],
            description="External channels for low-attendance alerts (in-app is always on)",
        ),
        Setting(
            "attendance.late_counts_as_present",
            {"type": "boolean"},
            True,
            description="Whether 'late' counts as attended in percentages",
        ),
    ),
    nav=(
        NavItem(
            "attendance", "Attendance", "/attendance", "attendance.record.view", "clipboard-check", group="Academics"
        ),
    ),
)
