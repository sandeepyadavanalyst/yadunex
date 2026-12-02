from yadunex.platform_core.common.modules import ModuleManifest, NavItem, Perm, Setting

STAFF_ROLES = ("director", "coordinator", "finance_manager", "exam_controller", "inventory_manager", "campus_admin")

MANIFESTS = [
    ModuleManifest(
        code="institute",
        name="Institute Management",
        tier="platform",
        toggleable=False,
        permissions=(
            Perm("institute.profile.view", "View institute profile", default_roles=STAFF_ROLES),
            Perm("institute.profile.update", "Edit institute profile and branding"),
        ),
        settings=(
            Setting(
                "institute.date_format",
                {"type": "string", "enum": ["DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD"]},
                "DD/MM/YYYY",
                description="Date display format",
            ),
            Setting(
                "institute.time_format",
                {"type": "string", "enum": ["12h", "24h"]},
                "12h",
                description="Time display format",
            ),
            Setting(
                "institute.week_start",
                {"type": "string", "enum": ["monday", "sunday", "saturday"]},
                "monday",
                description="First day of the week",
            ),
            Setting(
                "institute.academic_year_start_month",
                {"type": "integer", "minimum": 1, "maximum": 12},
                6,
                description="Month in which the academic year starts",
            ),
        ),
        nav=(
            NavItem(
                "institute", "Institute", "/institute", "institute.profile.view", "building", group="Administration"
            ),
        ),
    ),
    ModuleManifest(
        code="campus",
        name="Campus Management",
        tier="core",
        toggleable=False,
        depends_on={"institute": "hard"},
        permissions=(
            Perm("campus.campus.view", "View campuses", default_roles=(*STAFF_ROLES, "faculty")),
            Perm("campus.campus.create", "Create campuses"),
            Perm("campus.campus.update", "Edit campuses", default_roles=("campus_admin",)),
            Perm("campus.campus.delete", "Archive campuses", sensitive=True),
        ),
        nav=(NavItem("campuses", "Campuses", "/campuses", "campus.campus.view", "map-pin", group="Administration"),),
    ),
]
